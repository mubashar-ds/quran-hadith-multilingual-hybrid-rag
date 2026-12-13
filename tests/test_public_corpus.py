import json
from contextlib import closing
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend import main
from backend.services.embedding_service import MODEL_REVISION
from backend.services.public_corpus import read_release
from scripts.python.import_public_corpus import hadith_points, import_bundle
from scripts.python.prepare_public_inputs import translation_rows


def manifest(path):
    sources = []
    for corpus, urls in (("quran", ["https://tanzil.net/", "https://quranenc.com/", "https://quranenc.com/"]),
                         ("hadith", ["https://hadeethenc.com/"] * 3)):
        sources.extend({"corpus": corpus, "language": lang, "label": "Fixture metadata", "version": "fixture",
                        "url": url, "notice": "Test data."} for lang, url in zip(("ar", "en", "ur"), urls))
    data = {"quran": 6236, "hadith": 17, "sources": sources, "model_revision": MODEL_REVISION,
            "files": {name: "a" * 64 for name in
                      ("quran.json", "hadith.json", "quran-vectors.jsonl", "hadith-vectors.jsonl")}}
    path.write_text(json.dumps(data), encoding="utf-8")
    return data


def test_release_binds_each_language_to_expected_publisher(tmp_path):
    path = tmp_path / "manifest.json"
    data = manifest(path)
    release, digest = read_release(path)
    assert release.counts() == {"quran": 6236, "hadith": 17}
    assert len(digest) == 64
    data["sources"][1]["url"] = "https://hadeethenc.com/"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="supported profile"):
        read_release(path)


def test_public_library_shares_request_limit(monkeypatch):
    monkeypatch.setenv("RAG_PUBLIC_MANIFEST", "/fixture")
    api = FastAPI()
    api.get("/library/hadith")(lambda: [])
    api.post("/search")(lambda: [])
    main.install_public_limits(api)
    client = TestClient(api)
    for _ in range(30):
        assert client.get("/library/hadith").status_code == 200
    assert client.post("/search").status_code == 429


def test_public_import_refuses_other_store_configuration(monkeypatch):
    monkeypatch.delenv("RAG_PUBLIC_MANIFEST", raising=False)
    with pytest.raises(RuntimeError, match="dedicated public"):
        import_bundle(Path("/no-input"))


def test_reference_mismatch_cannot_reuse_a_vector(tmp_path):
    export = tmp_path / "test.jsonl"
    export.write_text(json.dumps({"id": 2, "payload": {"reference": "Unrelated fixture"}}), encoding="utf-8")
    row = {"document_id": 2, "reference": "HadeethEnc 2", "source_id": "hadeethenc:2",
           "source_reference": "2", "chapter_id": 1}
    with pytest.raises(ValueError, match="does not match"):
        list(hadith_points(export, {2: row}))


def test_translation_adapter_preserves_text_and_notes(tmp_path):
    import sqlite3

    path = tmp_path / "fixture.sqlite"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE translations (sura int, aya int, translation text, footnotes text)")
        db.execute("INSERT INTO translations VALUES (1, 1, ?, ?)", (" Text ", "Line 1\nLine 2 "))
    assert translation_rows(path) == {(1, 1): (" Text ", "Line 1\nLine 2 ")}


def test_exact_reference_uses_publisher_identifiers_without_reinterpreting_questions():
    from backend.api.routes import exact_reference

    assert exact_reference("Quran 2:255") == ("quran", "Quran 2:255")
    assert exact_reference("2:255") == ("quran", "Quran 2:255")
    assert exact_reference("\u0627\u0644\u0642\u0631\u0622\u0646 \u0662:\u0662\u0665\u0665") == ("quran", "Quran 2:255")
    assert exact_reference("\u0642\u0631\u0622\u0646 \u06f2:\u06f2\u06f5\u06f5") == ("quran", "Quran 2:255")
    assert exact_reference("HadeethEnc #1751") == ("hadith", "HadeethEnc 1751")
    assert exact_reference("Explain Quran 2:255") is None
    assert exact_reference("Sahih al-Bukhari 1751") is None



def test_quran_csv_checks_edition_and_preserves_text(tmp_path):
    import csv

    from scripts.python.prepare_public_inputs import quran_csv

    path = tmp_path / "english_saheeh_v1.1.2-csv.1.csv"
    header = ["id", "sura", "aya", "translation", "footnotes"]
    notice = ("# PLEASE DON'T REMOVE\n# Source: https://quranenc.com\n"
              "# Translation ID: english_saheeh\n# Edition (v1.1.2-csv.1)")
    for edition in ("english_saheeh", "other_edition"):
        with path.open("w", encoding="utf-8", newline="") as stream:
            csv.writer(stream).writerows([
                [notice.replace("english_saheeh", edition)], header,
                [1, 1, 1, " Unchanged fixture ", "First line\nSecond line "],
            ])
        if edition == "english_saheeh":
            rows, credit = quran_csv(tmp_path, "en")
            assert rows == {(1, 1): (" Unchanged fixture ", "First line\nSecond line ")}
            assert credit["notice"] == notice and credit["label"] == "QuranEnc English (english_saheeh)"
        else:
            with pytest.raises(ValueError, match="translation ID"):
                quran_csv(tmp_path, "en")



def test_public_point_readback_verifies_normalized_dense_and_sparse_values():
    from qdrant_client import QdrantClient, models

    from scripts.python.import_public_corpus import QDRANT_COLLECTION, verify_stored_points

    with closing(QdrantClient(":memory:")) as client:
        client.create_collection(QDRANT_COLLECTION, vectors_config={
            "dense": models.VectorParams(size=1024, distance=models.Distance.COSINE)
        }, sparse_vectors_config={"sparse": models.SparseVectorParams()})
        point = models.PointStruct(id=1, payload={"reference": "Synthetic test"}, vector={
            "dense": [3.0, 4.0] + [0.0] * 1022, "sparse": models.SparseVector(indices=[10], values=[0.25]),
        })
        client.upsert(QDRANT_COLLECTION, [point])
        verify_stored_points(client, iter([point]))
        changed = point.model_copy(deep=True)
        changed.vector["sparse"].values[0] = 0.5
        with pytest.raises(ValueError, match="Stored sparse vector"):
            verify_stored_points(client, iter([changed]))
