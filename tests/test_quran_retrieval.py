"""Synthetic, non-scriptural fixtures. IDs exercise production schemas only."""
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from psycopg2 import OperationalError
from qdrant_client import QdrantClient, models
from qdrant_client.http.exceptions import ResponseHandlingException

from backend.api import routes
from backend.main import app
from backend.services.embedding_service import normalize_query, validate_dense, validate_sparse
from backend.services.qdrant_service import QDRANT_COLLECTION, point_id, search
from scripts.python.quran_qdrant_ingestion import ingest, payload_for, points

DENSE = [1.0] + [0.0] * 1023


def row(qid):
    return (qid, 1, 1, qid, "Quran", "Opening", "name", "name", "name",
            "meccan", "original ar", "original ur", "original en")


def test_vector_checks_and_query_normalization():
    assert normalize_query("  e\u0301\n  صبر   ") == "é صبر"
    assert validate_dense(DENSE) == DENSE
    assert validate_sparse([9, 3], [0.5, 0.25]).indices == [3, 9]
    for invalid in (DENSE[:-1], [0.0] * 1024, [float("nan")] + DENSE[1:]):
        with pytest.raises(ValueError):
            validate_dense(invalid)
    for indices, values in (([1, 1], [1, 1]), ([-1], [1]), ([1], []), ([1], [float("inf")])):
        with pytest.raises(ValueError):
            validate_sparse(indices, values)


def export_record(qid):
    payload = payload_for(row(qid))
    return {"id": qid, "payload": payload, "vector": {
        "dense": DENSE, "sparse": {"indices": [3], "values": [0.5]},
    }}


def test_repeat_ingestion_and_corpus_isolation(tmp_path):
    path = tmp_path / "embeddings.jsonl"
    path.write_text("\n".join(json.dumps(export_record(i)) for i in (1, 2)), encoding="utf-8")
    rows = {i: row(i) for i in (1, 2)}
    with_client = QdrantClient(":memory:")
    try:
        assert ingest(with_client, path, rows) == 2
        other_id = point_id("bukhari", 1)
        assert other_id != point_id("quran", 1)
        with_client.upsert(QDRANT_COLLECTION, [models.PointStruct(
            id=other_id, payload={"corpus": "bukhari"},
            vector={"dense": DENSE, "sparse": validate_sparse([3], [1.0])},
        )])
        assert ingest(with_client, path, rows) == 2
        assert with_client.count(QDRANT_COLLECTION).count == 3
        assert {p.id for p in search(with_client, "lexical", None, validate_sparse([3], [1]), 5)} == {
            point_id("quran", 1), point_id("quran", 2),
        }
    finally:
        with_client.close()


def test_export_metadata_mismatch_fails_before_writes(tmp_path):
    path = tmp_path / "embeddings.jsonl"
    record = export_record(1)
    record["payload"]["ayah_id"] = 9
    path.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="metadata mismatch"):
        list(points(path, {1: row(1)}))


def test_native_rrf_promotes_agreement():
    client = QdrantClient(":memory:")
    try:
        client.create_collection(
            QDRANT_COLLECTION, vectors_config={"dense": models.VectorParams(size=2, distance=models.Distance.COSINE)},
            sparse_vectors_config={"sparse": models.SparseVectorParams()},
        )
        client.upsert(QDRANT_COLLECTION, [
            models.PointStruct(id=1, payload={"corpus": "quran"},
                               vector={"dense": [1, 0], "sparse": validate_sparse([9], [1])}),
            models.PointStruct(id=2, payload={"corpus": "quran"},
                               vector={"dense": [0.8, 0.6], "sparse": validate_sparse([3], [0.7])}),
            models.PointStruct(id=3, payload={"corpus": "quran"},
                               vector={"sparse": validate_sparse([3], [1])}),
        ])
        sparse = validate_sparse([3], [1])
        assert search(client, "semantic", [1, 0], None, 1)[0].id == 1
        assert search(client, "lexical", None, sparse, 1)[0].id == 3
        assert search(client, "hybrid", [1, 0], sparse, 1)[0].id == 2
    finally:
        client.close()


@pytest.fixture
def http(monkeypatch):
    monkeypatch.setattr(app.state, "encoder", SimpleNamespace(encode=lambda *_: (DENSE, None)), raising=False)
    monkeypatch.setattr(app.state, "qdrant", object(), raising=False)
    return TestClient(app)


@pytest.mark.parametrize("request_body", [
    {"text": " "}, {"text": "x" * 1025}, {"text": "x", "mode": "keyword"},
    {"text": "x", "top_k": 0}, {"text": "x", "top_k": 21}, {"text": "x", "top_k": "2"},
])
def test_invalid_requests(http, request_body):
    assert http.post("/search", json=request_body).status_code == 422


def test_outages_never_return_placeholder_evidence(http, monkeypatch):
    request = {"text": "patience", "mode": "semantic"}
    encoder = app.state.encoder
    monkeypatch.setattr(app.state, "encoder", None)
    assert http.post("/search", json=request).status_code == 503
    monkeypatch.setattr(app.state, "encoder", encoder)
    def qdrant_unavailable(*_):
        raise ResponseHandlingException(TimeoutError("private diagnostic"))

    monkeypatch.setattr(routes.qdrant_service, "search", qdrant_unavailable)
    response = http.post("/search", json=request)
    assert response.status_code == 503
    assert response.json() == {"detail": "Quran retrieval unavailable"}
    hit = SimpleNamespace(id=point_id("quran", 1), score=0.77, payload=payload_for(row(1)))
    monkeypatch.setattr(routes.qdrant_service, "search", lambda *_: [hit])
    monkeypatch.setattr(routes.postgres_service, "get_verses", lambda _: {})
    assert http.post("/search", json=request).status_code == 503

    def unavailable(_):
        raise OperationalError("private diagnostic")

    monkeypatch.setattr(routes.postgres_service, "get_verses", unavailable)
    response = http.post("/search", json=request)
    assert response.status_code == 503
    assert response.json() == {"detail": "Quran hydration unavailable"}


def test_rank_order_is_preserved_after_postgres_lookup(http, monkeypatch):
    hits = [SimpleNamespace(id=point_id("quran", i), score=score, payload=payload_for(row(i)))
            for i, score in [(2, 0.8), (1, 0.6)]]
    monkeypatch.setattr(routes.qdrant_service, "search", lambda *_: hits)
    monkeypatch.setattr(routes.postgres_service, "get_verses", lambda _: {
        i: dict(zip(routes.postgres_service.QURAN_COLUMNS, row(i))) for i in (1, 2)
    })
    response = http.post("/search", json={"text": "patience", "mode": "semantic"})
    assert response.status_code == 200
    data = response.json()
    assert [p["reference"] for p in data["top_results"]] == ["Quran 1:2", "Quran 1:1"]
    assert [p["score"] for p in data["top_results"]] == [0.8, 0.6]
    assert set(data["latency_ms"]) == {"embedding", "retrieval", "hydration", "total"}


def test_pinned_checkpoint_rejects_changed_or_alternate_files(tmp_path, monkeypatch):
    from hashlib import sha256

    from backend.services import embedding_service

    checkpoint = tmp_path / "pytorch_model.bin"
    fixture = b"synthetic checkpoint bytes; never deserialized"
    checkpoint.write_bytes(fixture)
    monkeypatch.setattr(embedding_service, "MODEL_SHA", {checkpoint.name: sha256(fixture).hexdigest()})
    embedding_service.verify_model_files(tmp_path)

    checkpoint.write_bytes(b"changed synthetic bytes")
    with pytest.raises(ValueError, match="failed verification"):
        embedding_service.verify_model_files(tmp_path)

    checkpoint.write_bytes(fixture)
    (tmp_path / "model.safetensors").write_bytes(b"alternate synthetic bytes")
    with pytest.raises(ValueError, match="Unexpected alternate"):
        embedding_service.verify_model_files(tmp_path)
