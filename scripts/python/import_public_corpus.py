"""Validate a publisher-sourced bundle and import it only into dedicated public stores."""
import argparse
import json
import os
from contextlib import closing
from hashlib import file_digest
from itertools import islice
from math import dist, hypot, isclose
from pathlib import Path
from time import perf_counter

from psycopg2.extras import Json, execute_values
from qdrant_client import QdrantClient, models

from backend.config.settings import POSTGRES_CONFIG, QDRANT_COLLECTION, QDRANT_URL
from backend.services.embedding_service import LocalEncoder, MODEL_REVISION, validate_dense, validate_sparse
from backend.services.postgres_service import HADITH_COLUMNS, HADITH_SELECT, QURAN_COLUMNS, connect, count_passages
from backend.services.public_corpus import PUBLIC_COLLECTION, PUBLIC_DB, PUBLIC_USER, read_release
from backend.services.qdrant_service import point_id
from scripts.python import bukhari_ingestion, quran_postgresql_ingestion, quran_qdrant_ingestion


def sha(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def canonical(root):
    quran_path = root / "quran.json"
    quran = quran_postgresql_ingestion.canonical_rows(quran_path)
    notes = {}
    by_surah = {}
    for row in json.loads(quran_path.read_text(encoding="utf-8-sig")):
        notes[row["quran_id"]] = source_notes(row)
        by_surah.setdefault(row["surah_id"], []).append(row["ayah_id"])
    if any(sorted(ids) != list(range(1, len(ids) + 1)) for ids in by_surah.values()):
        raise ValueError("Quran references must be contiguous within each surah")
    hadith = {}
    categories = {}
    for record in json.loads((root / "hadith.json").read_text(encoding="utf-8-sig")):
        key, chapter = record["document_id"], record["chapter_id"]
        if (type(key) is not int or key < 1 or key in hadith or type(chapter) is not int
                or not 1 <= chapter <= 9999 or record["source_id"] != f"hadeethenc:{key}"
                or record["source_reference"] != str(key) or record["reference"] != f"HadeethEnc {key}"
                or any(not isinstance(record[col], str) or not record[col].strip()
                       for col in ("arabic_text", "english_text", "urdu_text", "chapter_title"))):
            raise ValueError("Invalid or duplicate HadeethEnc ID, topic or language")
        if categories.setdefault(chapter, record["chapter_title"]) != record["chapter_title"]:
            raise ValueError("HadeethEnc topic titles disagree")
        hadith[key] = {**record, "source_notes": source_notes(record)}
    if not hadith or len(hadith) > 10000 or len(categories) > 1000:
        raise ValueError("Unexpected HadeethEnc coverage")
    return quran, notes, hadith


def source_notes(row):
    notes = row.get("source_notes", {})
    if (not isinstance(notes, dict) or not notes.keys() <= {"ar", "en", "ur"}
            or any(not isinstance(v, str) for v in notes.values())):
        raise ValueError("Keep publisher notes verbatim in language-keyed fields")
    return notes


def hadith_points(path, rows):
    seen = set()
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            item = json.loads(line)
            key = item["id"]
            if type(key) is not int or key not in rows or key in seen:
                raise ValueError("Unknown or duplicate Hadith vector ID")
            seen.add(key)
            original = bukhari_ingestion.payload_for(rows[key])
            if item["payload"] != original:
                raise ValueError("Hadith vector payload does not match the canonical row")
            yield models.PointStruct(
                id=point_id("hadith", key), payload=original,
                vector={"dense": validate_dense(item["vector"]["dense"]),
                        "sparse": validate_sparse(**item["vector"]["sparse"])},
            )
    if seen != rows.keys():
        raise ValueError("Hadith vectors do not cover the approved edition")


def verify_bundle(root):
    release, digest = read_release(root / "manifest.json")
    for name, checksum in release.files.items():
        if sha(root / name) != checksum:
            raise ValueError(f"Public bundle checksum mismatch: {name}")
    quran, notes, hadith = canonical(root)
    if release.counts() != {"quran": len(quran), "hadith": len(hadith)}:
        raise ValueError("Manifest counts differ from canonical coverage")
    for _ in quran_qdrant_ingestion.points(root / "quran-vectors.jsonl", quran):
        pass
    for _ in hadith_points(root / "hadith-vectors.jsonl", hadith):
        pass
    return release, digest, quran, notes, hadith


def write_hadith(rows):
    with closing(connect()) as conn, conn, conn.cursor() as cursor:
        cursor.execute("""CREATE TABLE IF NOT EXISTS bukhari_hadith (
            document_id integer PRIMARY KEY, source_id text UNIQUE NOT NULL, source_reference text UNIQUE NOT NULL,
            reference text NOT NULL, chapter_id integer NOT NULL, arabic_text text NOT NULL,
            urdu_text text NOT NULL, english_text text NOT NULL, source_notes jsonb, chapter_title text NOT NULL
        )""")
        expected = {key: tuple(row[col] for col in HADITH_COLUMNS + ("source_notes", "chapter_title"))
                    for key, row in rows.items()}
        execute_values(
            cursor, f"INSERT INTO bukhari_hadith ({HADITH_SELECT}, source_notes, chapter_title) "
            "VALUES %s ON CONFLICT (document_id) DO NOTHING",
            [(*row[:-2], Json(row[-2]), row[-1]) for row in expected.values()],
        )
        cursor.execute(f"SELECT {HADITH_SELECT}, source_notes, chapter_title FROM bukhari_hadith")
        if {row[0]: row for row in cursor.fetchall()} != expected:
            raise ValueError("Stored Hadith rows do not match the approved edition")


def verify_stored_points(client, points):
    """Match every expected UUID, payload and vector against Qdrant readback."""
    while expected_batch := list(islice(points, 128)):
        by_id = {str(point.id): point for point in expected_batch}
        actual_batch = client.retrieve(
            QDRANT_COLLECTION, ids=[point.id for point in expected_batch], with_payload=True, with_vectors=True
        )
        if len(actual_batch) != len(by_id) or {str(item.id) for item in actual_batch} != by_id.keys():
            raise ValueError("Stored Qdrant point IDs do not match the approved bundle")
        for actual in actual_batch:
            expected = by_id[str(actual.id)]
            if actual.payload != expected.payload:
                raise ValueError("Stored Qdrant payload differs from the canonical source")
            dense = validate_dense(actual.vector["dense"])
            reference = expected.vector["dense"]
            norm = hypot(*reference)
            # Cosine collections store normalized dense vectors. Qdrant rounds to float32.
            if dist(dense, (value / norm for value in reference)) > 1e-5:
                raise ValueError("Stored dense vector differs from the approved bundle")
            sparse = validate_sparse(**actual.vector["sparse"].model_dump())
            weights = expected.vector["sparse"]
            if sparse.indices != weights.indices or not all(
                isclose(a, b, rel_tol=1e-6, abs_tol=1e-8) for a, b in zip(sparse.values, weights.values, strict=True)
            ):
                raise ValueError("Stored sparse vector differs from the approved bundle")


def import_bundle(root):
    if (not os.getenv("RAG_PUBLIC_MANIFEST")
            or (POSTGRES_CONFIG["host"], POSTGRES_CONFIG["database"], POSTGRES_CONFIG["user"])
            != ("postgres", PUBLIC_DB, PUBLIC_USER)
            or (QDRANT_URL, QDRANT_COLLECTION) != ("http://qdrant:6333", PUBLIC_COLLECTION)):
        raise RuntimeError("Use the dedicated public corpus Compose project")
    release, digest, quran, notes, hadith = verify_bundle(root)
    if sha(Path(os.environ["RAG_PUBLIC_MANIFEST"])) != digest:
        raise ValueError("Runtime and import manifests differ")
    with closing(connect()) as conn, conn, conn.cursor() as cursor:
        cursor.execute("SELECT current_database(), current_user")
        if cursor.fetchone() != (PUBLIC_DB, PUBLIC_USER):
            raise RuntimeError("Unexpected database identity")
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", (62366963,))
        cursor.execute("CREATE TABLE IF NOT EXISTS public_corpus_release (sha256 text PRIMARY KEY)")
        cursor.execute("SELECT sha256 FROM public_corpus_release")
        installed = cursor.fetchall()
        if installed and installed != [(digest,)]:
            raise ValueError("Use fresh project volumes for a different public edition")
        cursor.execute("CREATE TABLE IF NOT EXISTS public_corpus_import (sha256 text PRIMARY KEY)")
        cursor.execute("SELECT sha256 FROM public_corpus_import")
        claimed = cursor.fetchall()
        if not claimed:
            cursor.execute("INSERT INTO public_corpus_import VALUES (%s)", (digest,))
        elif claimed != [(digest,)]:
            raise ValueError("Another public bundle already owns these volumes")
    path = root / "hadith-vectors.jsonl"
    quran_postgresql_ingestion.ingest(quran)
    with closing(connect()) as conn, conn, conn.cursor() as cursor:
        cursor.execute("ALTER TABLE quran_ayah ADD COLUMN IF NOT EXISTS source_notes jsonb")
        execute_values(cursor, "UPDATE quran_ayah SET source_notes = v.notes FROM (VALUES %s) "
                       "AS v(id, notes) WHERE quran_id = v.id",
                       [(key, Json(value)) for key, value in notes.items()], template="(%s,%s::jsonb)")
        cursor.execute("SELECT quran_id, source_notes FROM quran_ayah")
        if dict(cursor.fetchall()) != notes:
            raise ValueError("Stored Quran publisher notes differ from the approved edition")
    write_hadith(hadith)
    with closing(QdrantClient(url=QDRANT_URL, timeout=30)) as client:
        quran_qdrant_ingestion.ingest(client, root / "quran-vectors.jsonl", quran)
        points = hadith_points(path, hadith)
        while batch := list(islice(points, 128)):
            client.upsert(QDRANT_COLLECTION, batch, wait=True)
        verify_stored_points(client, quran_qdrant_ingestion.points(root / "quran-vectors.jsonl", quran))
        verify_stored_points(client, hadith_points(path, hadith))
        if client.count(QDRANT_COLLECTION, exact=True).count != sum(release.counts().values()):
            raise ValueError("Public vector coverage does not match the approved bundle")
    if count_passages() != release.counts():
        raise ValueError("Public database counts do not match the approved bundle")
    with closing(connect()) as conn, conn, conn.cursor() as cursor:
        cursor.execute("INSERT INTO public_corpus_release VALUES (%s) ON CONFLICT DO NOTHING", (digest,))
    print(f"Verified public corpus counts: {release.counts()}")


def build_vectors(root, model_dir):
    """Encode only the replacement edition, locally, using unchanged text and the pinned model."""
    if (root / "manifest.json").is_file():
        verify_bundle(root)
        print("Reusing the existing verified vector bundle")
        return
    quran, _, hadith = canonical(root)
    editions = json.loads((root / "editions.json").read_text(encoding="utf-8"))
    for name in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "TORCH_FORCE_WEIGHTS_ONLY_LOAD"):
        os.environ[name] = "1"
    encoder = LocalEncoder(model_dir)
    lists = {
        "quran": ((key, quran_qdrant_ingestion.payload_for(row), row[10], " ".join(row[10:13]))
                  for key, row in quran.items()),
        "hadith": ((key, bukhari_ingestion.payload_for(row), row["arabic_text"],
                    " ".join(row[lang] for lang in ("arabic_text", "urdu_text", "english_text")))
                   for key, row in hadith.items()),
    }
    for corpus, rows in lists.items():
        path = root / f"{corpus}-vectors.jsonl"
        checkpoints = root / f"{corpus}-vector-batches"
        checkpoints.mkdir(exist_ok=True)
        rows = list(rows)
        batch_size = 16
        profile = {"source_sha256": sha(root / f"{corpus}.json"), "model": MODEL_REVISION,
                   "representation": "unchanged-ar-dense-unchanged-trilingual-sparse-fp32", "batch_size": batch_size}
        profile_path = checkpoints / "profile.json"
        if profile_path.is_file():
            if json.loads(profile_path.read_text(encoding="utf-8")) != profile:
                raise ValueError("Checkpoints belong to different inputs or encoder settings")
        else:
            profile_path.write_text(json.dumps(profile), encoding="utf-8")

        # Keep similar token lengths together to reduce CPU padding, preserving publisher IDs.
        texts = [row[3] for row in rows]
        tokenizer = encoder.model.tokenizer
        lengths = []
        for start in range(0, len(texts), 256):
            lengths.extend(tokenizer(texts[start:start + 256], return_length=True,
                                     truncation=False, verbose=False)["length"])
        if max(lengths) > 8192:
            raise ValueError(f"{corpus} contains over-context records")
        ordered = sorted(zip(lengths, rows), key=lambda pair: (pair[0], pair[1][0]))
        lengths, rows = zip(*ordered)
        started = perf_counter()
        def read_checkpoint(checkpoint, ids, payloads):
            entries = [json.loads(line) for line in checkpoint.read_text(encoding="utf-8").splitlines()]
            if [(item["id"], item["payload"]) for item in entries] != list(zip(ids, payloads, strict=True)):
                raise ValueError(f"Checkpoint identifiers do not match inputs: {checkpoint.name}")
            for item in entries:
                validate_dense(item["vector"]["dense"])
                validate_sparse(**item["vector"]["sparse"])
            return entries

        for start in range(0, len(rows), batch_size):
            ids, payloads, arabic, trilingual = zip(*rows[start:start + batch_size])
            checkpoint = checkpoints / f"{start:05}.jsonl"
            if checkpoint.is_file():
                read_checkpoint(checkpoint, ids, payloads)
                continue
            # Attention memory grows with the square of sequence length. Keep long inputs whole
            # while shrinking the inner CPU batch, without changing checkpoint IDs or block sizes.
            longest = lengths[start + len(ids) - 1]
            micro_batch = max(1, min(batch_size, 12_000_000 // longest**2))
            dense = encoder.model.encode(list(arabic), batch_size=micro_batch, max_length=8192, return_dense=True,
                                         return_sparse=False, return_colbert_vecs=False)["dense_vecs"]
            sparse = encoder.model.encode(list(trilingual), batch_size=micro_batch, max_length=8192, return_dense=False,
                                          return_sparse=True, return_colbert_vecs=False)["lexical_weights"]
            partial = checkpoint.with_suffix(".partial")
            with partial.open("w", encoding="utf-8") as output:
                for key, payload, d, s in zip(ids, payloads, dense, sparse, strict=True):
                    validate_dense(d)
                    weights = validate_sparse([int(x) for x in s], list(s.values()))
                    output.write(json.dumps({"id": key, "payload": payload,
                                 "vector": {"dense": list(map(float, d)), "sparse": weights.model_dump()}}) + "\n")
            partial.replace(checkpoint)
            done = start + len(ids)
            if start == 0 or done % 160 == 0 or done == len(rows):
                print(f"{corpus}: {done}/{len(rows)} in {perf_counter() - started:.1f}s", flush=True)
        temp = path.with_suffix(".partial")
        with temp.open("w", encoding="utf-8") as output:
            for start in range(0, len(rows), batch_size):
                ids, payloads, _, _ = zip(*rows[start:start + batch_size])
                for entry in read_checkpoint(checkpoints / f"{start:05}.jsonl", ids, payloads):
                    output.write(json.dumps(entry) + "\n")
        temp.replace(path)
    names = ("quran.json", "hadith.json", "quran-vectors.jsonl", "hadith-vectors.jsonl")
    manifest = {"quran": len(quran), "hadith": len(hadith), "sources": editions,
                "model_revision": MODEL_REVISION, "files": {n: sha(root / n) for n in names}}
    (root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    verify_bundle(root)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("verify", "import", "encode"))
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--model", type=Path, default=Path("/model"))
    args = parser.parse_args()
    if args.action == "encode":
        build_vectors(args.bundle, args.model)
    elif args.action == "import":
        import_bundle(args.bundle)
    else:
        release, *_ = verify_bundle(args.bundle)
        print(release.counts())
