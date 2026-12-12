"""Aggregate dataset labeling only. No corpus text is read or returned."""
from types import SimpleNamespace

from fastapi.testclient import TestClient
from psycopg2 import OperationalError

from backend.config.settings import QDRANT_COLLECTION
from backend.main import app
from backend.services import postgres_service


def test_dataset_status_reports_live_counts_and_generation_state(monkeypatch):
    monkeypatch.setattr(postgres_service, "count_passages", lambda: {"quran": 6236, "hadith": 6963})
    monkeypatch.setattr(
        app.state, "qdrant",
        SimpleNamespace(count=lambda *args, **kwargs: SimpleNamespace(count=13199)),
        raising=False,
    )
    monkeypatch.setattr(app.state, "llm_authorized_corpora", frozenset({"quran"}), raising=False)
    monkeypatch.setattr(app.state, "llm", object(), raising=False)

    response = TestClient(app).get("/dataset")

    assert response.status_code == 200
    assert response.json() == {
        "kind": "private_research",
        "collection": QDRANT_COLLECTION,
        "indexed_passages": 13199,
        "counts": {"quran": 6236, "hadith": 6963},
        "consistent": True,
        "authorized_corpora": ["quran"],
        "provider_configured": True,
    }


def test_dataset_status_marks_index_mismatch(monkeypatch):
    monkeypatch.setattr(postgres_service, "count_passages", lambda: {"quran": 6236, "hadith": 6963})
    monkeypatch.setattr(
        app.state, "qdrant",
        SimpleNamespace(count=lambda *args, **kwargs: SimpleNamespace(count=13198)),
        raising=False,
    )
    monkeypatch.setattr(app.state, "llm_authorized_corpora", frozenset(), raising=False)
    monkeypatch.setattr(app.state, "llm", None, raising=False)

    assert TestClient(app).get("/dataset").json()["consistent"] is False


def test_dataset_status_does_not_expose_database_errors(monkeypatch):
    def unavailable():
        raise OperationalError("private database detail")

    monkeypatch.setattr(postgres_service, "count_passages", unavailable)
    monkeypatch.setattr(
        app.state, "qdrant",
        SimpleNamespace(count=lambda *args, **kwargs: SimpleNamespace(count=0)),
        raising=False,
    )

    response = TestClient(app).get("/dataset")

    assert response.status_code == 503
    assert response.json() == {"detail": "Dataset status unavailable"}
    assert "private database detail" not in response.text


def test_demo_blocks_scripture_library(monkeypatch):
    monkeypatch.setattr(app.state, "dataset_kind", "fictional_demo", raising=False)
    client = TestClient(app)
    for path in ("/library/quran", "/library/hadith/1"):
        assert client.get(path).status_code == 404


def test_public_request_limit_applies_across_generation_and_retrieval():
    from fastapi import FastAPI
    from scripts.python.serve_fictional_demo import install_public_limits

    demo = FastAPI()
    demo.post("/search")(lambda: {"ok": True})
    demo.post("/answer")(lambda: {"ok": True})
    demo.get("/health")(lambda: {"ok": True})
    install_public_limits(demo)
    client = TestClient(demo)
    for _ in range(30):
        assert client.post("/search").status_code == 200
    refused = client.post("/answer")
    assert refused.status_code == 429
    assert refused.headers["Retry-After"] == "5"
    assert client.get("/health").status_code == 200
