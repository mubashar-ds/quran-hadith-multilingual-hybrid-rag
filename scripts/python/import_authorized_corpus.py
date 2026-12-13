"""Preflight and import the authorized snapshots into the dedicated corpus stores."""
import argparse
import json
import os
from contextlib import closing
from pathlib import Path

from qdrant_client import QdrantClient

from backend.config.settings import POSTGRES_CONFIG, QDRANT_COLLECTION, QDRANT_URL
from backend.services.postgres_service import connect, count_passages
from backend.services.qdrant_service import FILTERS, HADITH_EXPECTED_COUNT, QURAN_EXPECTED_COUNT
from scripts.python import bukhari_ingestion, quran_postgresql_ingestion, quran_qdrant_ingestion
from scripts.python.bukhari_embeddings import sha


def verify_batches(directory):
    checksums = json.loads((directory / "checksums.json").read_text(encoding="utf-8"))
    required = {"manifest.json", "gpu-run.json", *(p.name for p in directory.glob("batch-*.json"))}
    if checksums.keys() != required:
        raise ValueError("Bukhari checksum inventory differs from the batch export")
    for name, digest in checksums.items():
        if sha(directory / name) != digest:
            raise ValueError(f"Bukhari export checksum mismatch: {name}")


def import_corpus(root):
    if (
        os.getenv("RAG_CORPUS_MODE") != "1"
        or (POSTGRES_CONFIG["host"], POSTGRES_CONFIG["port"], POSTGRES_CONFIG["database"], POSTGRES_CONFIG["user"])
        != ("postgres", 5432, "authorized_corpus", "corpus_rag")
        or (QDRANT_URL, QDRANT_COLLECTION) != ("http://qdrant:6333", "authorized_quran_bukhari_v1")
    ):
        raise RuntimeError("Use the dedicated authorized-corpus Compose configuration")

    canon = root / "quran" / "3_Al_Quran_Dataset_FINAL.json"
    vectors = root / "quran" / "Quran_Embeddings_Qdrant.jsonl"
    batches = root / "bukhari-batches"

    # Preflight both corpora before any database writes. Iteration validates without
    # retaining a second copy of the Quran vectors in memory.
    quran = quran_postgresql_ingestion.canonical_rows(canon)
    for _ in quran_qdrant_ingestion.points(vectors, quran):
        pass
    verify_batches(batches)
    hadith, batch_size = bukhari_ingestion.validated_inputs(batches, root / "bukhari")

    with closing(connect()) as connection, connection.cursor() as cursor:
        cursor.execute("SELECT current_database(), current_user")
        if cursor.fetchone() != ("authorized_corpus", "corpus_rag"):
            raise RuntimeError("PostgreSQL did not confirm the dedicated database identity")

    with closing(QdrantClient(url=QDRANT_URL, timeout=30)) as client:
        quran_postgresql_ingestion.ingest(quran)
        quran_qdrant_ingestion.ingest(client, vectors, quran)
        bukhari_ingestion.ingest_validated(client, batches, hadith, batch_size)
        expected = {"quran": QURAN_EXPECTED_COUNT, "hadith": HADITH_EXPECTED_COUNT}
        actual = {
            corpus: client.count(QDRANT_COLLECTION, count_filter=FILTERS[corpus], exact=True).count
            for corpus in expected
        }
        total = client.count(QDRANT_COLLECTION, exact=True).count
    if count_passages() != expected or actual != expected or total != sum(expected.values()):
        raise RuntimeError("Corpus import totals do not agree")
    print(f"Verified {expected['quran']} Quran and {expected['hadith']} Bukhari rows and points ({total} total)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Read-only mount containing the approved inputs")
    import_corpus(parser.parse_args().source)
