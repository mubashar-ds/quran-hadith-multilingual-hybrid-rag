"""Synthetic, non-scriptural fixtures. IDs exercise production schemas only."""
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient, models

from backend.api import routes
from backend.main import app
from backend.services.embedding_service import validate_sparse
from backend.services.qdrant_service import QDRANT_COLLECTION, point_id, search
from scripts.python.bukhari_embeddings import FILES, arabic, context_plan, describe, encode, validated
from scripts.python.bukhari_ingestion import load_vectors, payload_for


def fixture_data(path):
    canonical = {"hadith_id": 1, "book": "Sahih Bukhari", "chapter_id": 1,
                 "arabic_text": "نَصّ", "english_text": "Text", "urdu_text": "متن"}
    source = {"doc_id": "H_Bukhari_1", **canonical}
    compound = {**source, "doc_id": "H_Bukhari_1, 2", "hadith_id": "1, 2"}
    intermediate = {**canonical, "normalized_ur": "متن", "normalized_en": "text"}
    final = {key: value for key, value in intermediate.items() if key != "arabic_text"}
    for name, rows in zip(FILES, ([canonical], [source, compound], [intermediate], final)):
        target = path / name
        target.parent.mkdir(exist_ok=True)
        target.write_text(json.dumps(rows), encoding="utf-8")


def test_source_reference_and_preprocessing_alignment(tmp_path):
    fixture_data(tmp_path)
    rows, audit = validated(tmp_path)
    assert rows[1]["source_reference"] == "1"
    assert rows[1]["dense_text"] == "نص"
    assert audit["snapshot_exclusions"] == {"H_Bukhari_1, 2": "compound_or_non_numeric_source_reference"}
    target = tmp_path / FILES[3]
    target.write_text(target.read_text().replace('"text"', '"wrong"'), encoding="utf-8")
    with pytest.raises(ValueError, match="Final JSONL mismatch"):
        validated(tmp_path)


def test_length_and_normalization_rules():
    assert arabic("  نَـصّ  ") == "نص"
    assert describe([500, 513, 8193])["over_512"] == 2
    assert describe([500, 513, 8193])["over_8192"] == 1
    assert context_plan(["short", "long", "oversize"], [8, 512, 4000], [500, 8192, 8193]) == [
        ("short", 8, 500), ("long", 512, 8192),
    ]


def test_embedding_batch_is_json_serializable():
    import numpy as np

    class Model:
        def encode(self, inputs, **kwargs):
            assert kwargs["return_colbert_vecs"] is False
            return {"dense_vecs": np.ones((len(inputs), 1024), dtype=np.float32),
                    "lexical_weights": [{"3": 0.5} for _ in inputs]}

    rows = [{"document_id": 1, "dense_text": "ar", "sparse_text": "ar ur en"}]
    assert json.loads(json.dumps(encode(Model(), rows, 512)))[0]["document_id"] == 1


def test_ingestion_and_all_corpus_modes(tmp_path, monkeypatch):
    monkeypatch.setattr(routes.qdrant_service, "HADITH_EXPECTED_COUNT", 1)
    fixture_data(tmp_path)
    rows, _ = validated(tmp_path)
    vectors = [1.0] + [0.0] * 1023
    sparse = validate_sparse([3], [1.0])
    batch = tmp_path / "batch-000000.json"
    from contextlib import closing
    with closing(QdrantClient(":memory:")) as client:
        client.create_collection(
            QDRANT_COLLECTION, vectors_config={"dense": models.VectorParams(size=1024, distance=models.Distance.COSINE)},
            sparse_vectors_config={"sparse": models.SparseVectorParams()},
        )
        quran = point_id("quran", 1)
        hadith = point_id("hadith", 1)
        assert quran != hadith
        client.upsert(QDRANT_COLLECTION, [models.PointStruct(
            id=quran, vector={"dense": vectors, "sparse": sparse},
            payload={"corpus": "quran", "document_id": 1},
        )])
        with pytest.raises(ValueError, match="not loaded"):
            search(client, "hybrid", vectors, sparse, 2, "both")
        with pytest.raises(ValueError, match="batch files"):
            load_vectors(client, tmp_path, rows, 1)
        assert client.count(QDRANT_COLLECTION).count == 1
        batch.write_text(json.dumps([{"document_id": 1, "dense": vectors,
                                     "sparse": sparse.model_dump()}]), encoding="utf-8")
        for _ in range(2):
            load_vectors(client, tmp_path, rows, 1)
        assert client.count(QDRANT_COLLECTION).count == 2
        for mode in ("semantic", "lexical", "hybrid"):
            for corpus, expected in (("quran", {quran}), ("hadith", {hadith}), ("both", {quran, hadith})):
                assert {p.id for p in search(client, mode, vectors, sparse, 2, corpus)} == expected


def test_combined_hydration_preserves_rank_and_equal_numeric_ids(tmp_path, monkeypatch):
    fixture_data(tmp_path)
    rows, _ = validated(tmp_path)
    hadith = rows[1]
    quran = {"quran_id": 1, "juz_id": 1, "surah_id": 1, "ayah_id": 1, "source": "Quran",
             "surah_type": "meccan", "text_ar": "original ar", "text_ur": "original ur",
             "text_en": "original en", "surah_name_ar": "name", "surah_name_ur": "name",
             "surah_name_en": "name", "transliteration": "opening"}
    quran_payload = {**quran, "corpus": "quran", "document_id": 1, "reference": "Quran 1:1"}
    points = [SimpleNamespace(id=point_id("hadith", 1), score=1.0, payload=payload_for(hadith)),
              SimpleNamespace(id=point_id("quran", 1), score=0.6, payload=quran_payload)]
    monkeypatch.setattr(app.state, "encoder", SimpleNamespace(encode=lambda *_: ([], None)), raising=False)
    monkeypatch.setattr(app.state, "qdrant", object(), raising=False)
    monkeypatch.setattr(routes.qdrant_service, "search", lambda *_: points)
    monkeypatch.setattr(routes.postgres_service, "get_verses", lambda _: {1: quran})
    monkeypatch.setattr(routes.postgres_service, "get_hadith", lambda _: {1: hadith})
    with_client = TestClient(app)
    response = with_client.post("/search", json={"text": "query", "corpus": "both"})
    assert response.status_code == 200
    assert [(r["corpus"], r["reference"]) for r in response.json()["top_results"]] == [
        ("hadith", hadith["reference"]), ("quran", "Quran 1:1"),
    ]
    assert with_client.post("/search", json={"text": "query", "corpus": "unknown"}).status_code == 422
