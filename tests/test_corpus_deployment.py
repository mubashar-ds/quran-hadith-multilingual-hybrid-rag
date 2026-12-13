import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend import main
from backend.services import postgres_service, qdrant_service
from scripts.python import import_authorized_corpus as importer
from scripts.python.bukhari_embeddings import sha


def test_corpus_readiness_requires_each_store_count(monkeypatch):
    expected = {"quran": qdrant_service.QURAN_EXPECTED_COUNT, "hadith": qdrant_service.HADITH_EXPECTED_COUNT}
    monkeypatch.setattr(postgres_service, "count_passages", lambda: expected)
    counts = {id(qdrant_service.FILTERS[name]): count for name, count in expected.items()}

    def count(*args, count_filter=None, **kwargs):
        return SimpleNamespace(count=sum(expected.values()) if count_filter is None else counts[id(count_filter)])

    monkeypatch.setattr(main.app.state, "qdrant", SimpleNamespace(count=count), raising=False)
    client = TestClient(main.app)
    monkeypatch.setattr(main.app.state, "encoder", None, raising=False)
    assert client.get("/ready").status_code == 503
    monkeypatch.setattr(main.app.state, "encoder", object())
    assert client.get("/ready").json()["indexed_passages"] == sum(expected.values())
    counts[id(qdrant_service.QURAN_FILTER)] -= 1
    counts[id(qdrant_service.HADITH_FILTER)] += 1
    assert client.get("/ready").status_code == 503


def test_corpus_mode_does_not_configure_groq_by_default(monkeypatch):
    monkeypatch.delenv("RAG_CORPUS_GENERATION", raising=False)
    monkeypatch.setenv("RAG_CORPUS_MODE", "1")
    monkeypatch.setenv("LLM_AUTHORIZED_CORPORA", "quran,hadith")
    monkeypatch.setenv("LLM_FREE_PLAN_CONFIRMED", "1")
    monkeypatch.setattr(main, "LocalEncoder", lambda path: object())
    monkeypatch.setattr(main, "QdrantClient", lambda **kwargs: SimpleNamespace(close=lambda: None))

    def fail():
        pytest.fail("Corpus mode attempted to configure a hosted provider")

    monkeypatch.setattr(main.GroqClient, "from_env", fail)
    with TestClient(main.app) as client:
        assert client.get("/health").status_code == 200
        assert main.app.state.llm is None
        assert not main.app.state.llm_authorized_corpora


def test_import_rejects_wrong_environment_before_reading_assets(monkeypatch, tmp_path):
    monkeypatch.delenv("RAG_CORPUS_MODE", raising=False)
    with pytest.raises(RuntimeError, match="dedicated"):
        importer.import_corpus(tmp_path / "missing")


def test_batch_checksums_require_every_file_and_match_bytes(tmp_path):
    for name in ("manifest.json", "gpu-run.json", "batch-000000.json"):
        (tmp_path / name).write_text("{}", encoding="utf-8")
    ledger = tmp_path / "checksums.json"
    entries = {path.name: sha(path) for path in tmp_path.iterdir()}
    ledger.write_text(json.dumps(entries), encoding="utf-8")
    importer.verify_batches(tmp_path)
    (tmp_path / "batch-000000.json").write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="checksum mismatch"):
        importer.verify_batches(tmp_path)


@pytest.mark.parametrize(("configured", "expected"), [
    ("quran", {"quran"}),
    ("hadith", {"hadith"}),
    ("quran,hadith", {"quran", "hadith"}),
    ("both", set()),
    ("quran,unknown", set()),
    ("", set()),
])
def test_corpus_opt_in_requires_named_corpora(monkeypatch, configured, expected):
    monkeypatch.setenv("RAG_CORPUS_MODE", "1")
    monkeypatch.setenv("RAG_CORPUS_GENERATION", "1")
    monkeypatch.setenv("LLM_AUTHORIZED_CORPORA", configured)
    monkeypatch.setattr(main, "LocalEncoder", lambda path: object())
    monkeypatch.setattr(main, "QdrantClient", lambda **kwargs: SimpleNamespace(close=lambda: None))

    async def close():
        pass

    provider = SimpleNamespace(close=close)
    calls = []
    def from_env():
        calls.append(True)
        return provider

    monkeypatch.setattr(main.GroqClient, "from_env", from_env)
    with TestClient(main.app):
        assert main.app.state.llm_authorized_corpora == expected
        assert main.app.state.llm is (provider if expected else None)
    assert len(calls) == bool(expected)


def test_corpus_provider_uses_only_file_secret_and_supported_models(monkeypatch, tmp_path):
    monkeypatch.setenv("RAG_CORPUS_MODE", "1")
    monkeypatch.setenv("RAG_CORPUS_GENERATION", "1")
    monkeypatch.setenv("LLM_FREE_PLAN_CONFIRMED", "1")
    monkeypatch.setenv("LLM_API_KEY", "synthetic-inline-token")
    monkeypatch.delenv("LLM_API_KEY_FILE", raising=False)
    assert main.GroqClient.from_env() is None

    secret = tmp_path / "test-key"
    secret.write_text("synthetic-mounted-token\n", encoding="utf-8")
    monkeypatch.setenv("LLM_API_KEY_FILE", str(secret))
    monkeypatch.setenv("LLM_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setenv("LLM_REASONING_EFFORT", "medium")
    monkeypatch.setenv("LLM_MAX_COMPLETION_TOKENS", "2048")
    monkeypatch.setenv("LLM_FREE_PLAN_CONFIRMED", "0")
    assert main.GroqClient.from_env() is None
    monkeypatch.setenv("LLM_FREE_PLAN_CONFIRMED", "1")
    provider = main.GroqClient.from_env()
    try:
        assert provider.model == "openai/gpt-oss-120b"
        assert provider.reasoning_effort == "medium"
        assert provider.completion_tokens == 2048
        assert provider._http.headers["Authorization"] == "Bearer synthetic-mounted-token"
    finally:
        asyncio.run(provider.close())
    monkeypatch.setenv("RAG_CORPUS_GENERATION", "0")
    assert main.GroqClient.from_env() is None


def test_retrieval_eval_partial_labels_exclude_recall():
    from scripts.python.evaluate_corpus_retrieval import score_query

    labels = [
        {"reference": "source A", "judgment": "relevant"},
        {"reference": "source B", "judgment": "relevant"},
        {"reference": "source C", "judgment": "nonrelevant"},
    ]
    candidates = ["source C", "unjudged", "source A"]
    assert score_query(candidates, labels, False) == {"hit": 1, "rr": 1/3, "recall": None}
    assert score_query(candidates, labels, True) == {"hit": 1, "rr": 1/3, "recall": .5}
