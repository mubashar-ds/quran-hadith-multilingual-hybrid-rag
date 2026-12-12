"""Public release boundary checks using synthetic, non-scriptural records."""
from fastapi.testclient import TestClient
from psycopg2 import OperationalError

from backend.main import app
from backend.services import postgres_service


def test_library_uses_corpus_partition_and_page_limits(monkeypatch):
    calls = []
    def passages(corpus, section_id, limit, offset):
        calls.append((corpus, section_id, limit, offset))
        return [{"id": i, "english_text": "Synthetic transport fixture"} for i in range(limit)]

    monkeypatch.setattr(postgres_service, "list_passages", passages)
    client = TestClient(app)
    result = client.get("/library/hadith/9?limit=2&offset=8")
    assert result.status_code == 200
    assert result.json()["next_offset"] == 10
    assert len(result.json()["items"]) == 2
    assert calls == [("hadith", 9, 3, 8)]
    assert client.get("/library/quran/9?limit=101").status_code == 422
    assert client.get("/library/quran/0").status_code == 422
    assert client.get("/library/both").status_code == 422


def test_missing_data_and_database_errors(monkeypatch):
    client = TestClient(app)
    monkeypatch.setattr(postgres_service, "list_sections", lambda _: [])
    monkeypatch.setattr(postgres_service, "list_passages", lambda *_: [])
    assert client.get("/library/quran").status_code == 503
    assert client.get("/library/quran/1").status_code == 503
    monkeypatch.setattr(postgres_service, "list_sections", lambda _: [{"id": 9}])
    assert client.get("/library/quran/1").status_code == 404

    def unavailable(*_):
        raise OperationalError("Internal connection detail")

    monkeypatch.setattr(postgres_service, "list_sections", unavailable)
    response = client.get("/library/hadith")
    assert response.status_code == 503
    assert "Internal connection detail" not in response.text
