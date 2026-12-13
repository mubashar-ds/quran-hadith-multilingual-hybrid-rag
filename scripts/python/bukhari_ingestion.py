"""Import complete, validated Bukhari vector batches without replacing Quran data."""
import argparse
import json
from contextlib import closing
from pathlib import Path

from dotenv import load_dotenv
from psycopg2.extras import execute_values
from qdrant_client import QdrantClient, models

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    load_dotenv(ROOT / "backend/.env")

from backend.config.settings import QDRANT_COLLECTION, QDRANT_URL
from backend.services.embedding_service import DIMENSION, MODEL_REVISION, validate_dense, validate_sparse
from backend.services.postgres_service import HADITH_COLUMNS, HADITH_SELECT, connect
from backend.services.qdrant_service import HADITH_EXPECTED_COUNT, HADITH_FILTER, point_id
from scripts.python.bukhari_embeddings import DATA, MODEL_SHA, WORK, validated

METADATA = ("document_id", "reference", "source_id", "source_reference", "chapter_id")


def payload_for(row):
    return {"corpus": "hadith", **{key: row[key] for key in METADATA}}


def batches(directory, rows, batch_size):
    ids = list(rows)
    expected = {f"batch-{offset:06}.json" for offset in range(0, len(ids), batch_size)}
    if {path.name for path in directory.glob("batch-*.json")} != expected:
        raise ValueError("Missing or unexpected Bukhari embedding batch files")
    for offset in range(0, len(ids), batch_size):
        records = json.loads((directory / f"batch-{offset:06}.json").read_text())
        if [record["document_id"] for record in records] != ids[offset:offset + batch_size]:
            raise ValueError("Bukhari batch keys do not match the validated source")
        yield [models.PointStruct(
            id=point_id("hadith", record["document_id"]),
            payload=payload_for(rows[record["document_id"]]),
            vector={"dense": validate_dense(record["dense"]),
                    "sparse": validate_sparse(**record["sparse"])},
        ) for record in records]


def load_vectors(client, directory, rows, batch_size):
    config = client.get_collection(QDRANT_COLLECTION).config.params
    if (not isinstance(config.vectors, dict) or "dense" not in config.vectors
            or config.vectors["dense"].size != DIMENSION
            or config.vectors["dense"].distance != models.Distance.COSINE
            or "sparse" not in (config.sparse_vectors or {})):
        raise ValueError("The existing Quran collection must use the Phase 3A schema")
    for _ in batches(directory, rows, batch_size):
        pass
    for points in batches(directory, rows, batch_size):
        client.upsert(QDRANT_COLLECTION, points, wait=True)
    seen = set()
    offset = None
    while True:
        points, offset = client.scroll(
            QDRANT_COLLECTION, scroll_filter=HADITH_FILTER, limit=64, offset=offset,
            with_payload=True, with_vectors=True,
        )
        for point in points:
            key = point.payload["document_id"]
            if (key in seen or key not in rows or str(point.id) != point_id("hadith", key)
                    or point.payload != payload_for(rows[key])):
                raise ValueError("Stored Bukhari point identity mismatch")
            validate_dense(point.vector["dense"])
            validate_sparse(**point.vector["sparse"].model_dump())
            seen.add(key)
        if offset is None:
            break
    if seen != rows.keys():
        raise ValueError("Bukhari point coverage mismatch")


def validated_inputs(directory, data):
    rows, audit = validated(data)
    manifest = json.loads((directory / "manifest.json").read_text())
    if (
        manifest["files_sha256"] != audit["files_sha256"]
        or manifest["revision"] != MODEL_REVISION
        or any(manifest["model_files_sha256"].get(name) != digest for name, digest in MODEL_SHA.items())
        or not 512 <= manifest["max_length"] <= 8192 or manifest["colbert"] is not False
        or not 1 <= manifest["batch"] <= 16
    ):
        raise ValueError("Embedding manifest differs from the verified input schema")
    # These source records exceed the context and are deliberately held for review.
    if manifest["context_excluded_ids"] != [2661, 4141, 4418, 4750]:
        raise ValueError("Unexpected context exclusions for this snapshot")
    rows = {k: v for k, v in rows.items() if k not in manifest["context_excluded_ids"]}
    if len(rows) != HADITH_EXPECTED_COUNT or manifest["selected"] != len(rows):
        raise ValueError("Bukhari manifest coverage mismatch")
    for _ in batches(directory, rows, manifest["batch"]):
        pass
    return rows, manifest["batch"]


def ingest(client, directory, data):
    rows, batch_size = validated_inputs(directory, data)
    return ingest_validated(client, directory, rows, batch_size)


def ingest_validated(client, directory, rows, batch_size):
    expected = {k: tuple(row[col] for col in HADITH_COLUMNS) for k, row in rows.items()}
    assignments = ", ".join(f"{key} = EXCLUDED.{key}" for key in HADITH_COLUMNS[1:])
    with closing(connect()) as connection, connection, connection.cursor() as cursor:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS bukhari_hadith (
                document_id integer PRIMARY KEY, source_id text UNIQUE NOT NULL,
                source_reference text UNIQUE NOT NULL, reference text NOT NULL,
                chapter_id integer NOT NULL, arabic_text text NOT NULL,
                urdu_text text NOT NULL, english_text text NOT NULL
            )
        """)
        execute_values(
            cursor, f"INSERT INTO bukhari_hadith ({HADITH_SELECT}) VALUES %s "
            f"ON CONFLICT (document_id) DO UPDATE SET {assignments}",
            list(expected.values()), page_size=250,
        )
        cursor.execute(f"SELECT {HADITH_SELECT} FROM bukhari_hadith")
        if {row[0]: row for row in cursor.fetchall()} != expected:
            raise ValueError("Canonical Bukhari table does not match the validated subset")
    load_vectors(client, directory, rows, batch_size)
    return len(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=WORK)
    parser.add_argument("--data", type=Path, default=DATA)
    args = parser.parse_args()
    client = QdrantClient(url=QDRANT_URL, timeout=30)
    try:
        print(f"Bukhari aligned: {ingest(client, args.input, args.data)}")
    finally:
        client.close()
