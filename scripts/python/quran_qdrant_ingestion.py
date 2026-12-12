import argparse
import os
import json
from pathlib import Path

from dotenv import load_dotenv
from qdrant_client import QdrantClient, models

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    load_dotenv(ROOT / "backend/.env")

EMBEDDINGS = Path(os.environ.get("QURAN_EMBEDDINGS_PATH") or ROOT / "local-data/quran/Quran_Embeddings_Qdrant.jsonl")



from backend.config.settings import QDRANT_COLLECTION, QDRANT_URL
from backend.services.embedding_service import DIMENSION, validate_dense, validate_sparse
from backend.services.qdrant_service import QURAN_FILTER, point_id
from scripts.python.quran_postgresql_ingestion import CANONICAL, canonical_rows


def payload_for(row):
    qid, juz, surah, ayah, source, *rest = row
    return {
        "corpus": "quran", "document_id": qid, "quran_id": qid, "juz_id": juz,
        "surah_id": surah, "ayah_id": ayah, "surah_type": row[9], "source": source,
        "reference": f"Quran {surah}:{ayah}",
    }


def points(path, rows):
    seen = set()
    with path.open(encoding="utf-8-sig") as stream:
        for line_number, line in enumerate(stream, 1):
            record = json.loads(line)
            qid = record["id"]
            if type(qid) is not int or qid not in rows or qid in seen:
                raise ValueError(f"Unknown or duplicate embedding ID at line {line_number}")
            seen.add(qid)
            payload = payload_for(rows[qid])
            original = record["payload"]
            fields = ("quran_id", "juz_id", "surah_id", "ayah_id", "surah_type", "source")
            if any(original[key] != payload[key] for key in fields):
                raise ValueError(f"Embedding metadata mismatch at line {line_number}")
            vectors = record["vector"]
            sparse = vectors["sparse"]
            yield models.PointStruct(
                id=point_id("quran", qid), payload=payload,
                vector={"dense": validate_dense(vectors["dense"]),
                        "sparse": validate_sparse(sparse["indices"], sparse["values"])},
            )
    if seen != rows.keys():
        raise ValueError("Embedding export does not cover the canonical Quran")


def ingest(client, path, rows):
    # Validate the entire stream before the first write.
    for _ in points(path, rows):
        pass
    if not client.collection_exists(QDRANT_COLLECTION):
        client.create_collection(
            QDRANT_COLLECTION,
            vectors_config={"dense": models.VectorParams(size=DIMENSION, distance=models.Distance.COSINE)},
            sparse_vectors_config={"sparse": models.SparseVectorParams()},
        )
    params = client.get_collection(QDRANT_COLLECTION).config.params
    vectors = params.vectors
    if (
        not isinstance(vectors, dict) or "dense" not in vectors
        or vectors["dense"].size != DIMENSION or vectors["dense"].distance != models.Distance.COSINE
        or "sparse" not in (params.sparse_vectors or {})
    ):
        raise ValueError("Existing Qdrant collection has incompatible vector configuration")
    batch = []
    for point in points(path, rows):
        batch.append(point)
        if len(batch) == 128:
            client.upsert(QDRANT_COLLECTION, batch, wait=True)
            batch = []
    if batch:
        client.upsert(QDRANT_COLLECTION, batch, wait=True)

    seen = set()
    offset = None
    while True:
        records, offset = client.scroll(
            QDRANT_COLLECTION, scroll_filter=QURAN_FILTER, limit=128, offset=offset,
            with_payload=True, with_vectors=True,
        )
        for record in records:
            qid = record.payload["quran_id"]
            if (
                qid in seen or str(record.id) != point_id("quran", qid)
                or record.payload != payload_for(rows[qid])
                or not isinstance(record.vector, dict)
                or len(record.vector["dense"]) != DIMENSION
                or not record.vector["sparse"].indices
            ):
                raise ValueError("Stored Quran point does not align with the canonical record")
            seen.add(qid)
        if offset is None:
            break
    if seen != rows.keys():
        raise ValueError("Stored Qdrant Quran coverage is incomplete")
    return len(seen)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--canonical", type=Path, default=CANONICAL)
    parser.add_argument("--embeddings", type=Path, default=EMBEDDINGS)
    args = parser.parse_args()
    client = QdrantClient(url=QDRANT_URL, timeout=30)
    try:
        print(f"Qdrant: {ingest(client, args.embeddings, canonical_rows(args.canonical))} aligned Quran points")
    finally:
        client.close()
