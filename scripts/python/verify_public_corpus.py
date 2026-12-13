"""Validate loopback acceptance. Use a browser for the Cloudflare route."""
import argparse
import json
from collections import deque
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

QUERIES = {"en": "patience during hardship", "ar": "\u0627\u0644\u0635\u0628\u0631", "ur": "\u0635\u0628\u0631"}


def run(origin, manifest):
    assert urlsplit(origin).hostname in {"127.0.0.1", "localhost"}, "Use the loopback origin"
    expected = {key: manifest[key] for key in ("quran", "hadith")}
    recent = deque()

    def pace():
        # Search and library share a 30-per-minute deployment budget.
        while recent and monotonic() - recent[0] >= 61:
            recent.popleft()
        if len(recent) >= 25:
            sleep(max(0, 61 - (monotonic() - recent.popleft())))
        recent.append(monotonic())

    def get(path, body=None, status=200):
        if path == "/search" or path.startswith("/library/"):
            pace()
        request = Request(origin + path, None if body is None else json.dumps(body).encode(),
                          {"Content-Type": "application/json"} if body is not None else {})
        try:
            with urlopen(request, timeout=45) as response:
                assert response.status == status, (path, response.status)
                if status == 200 and path != "/":
                    return json.load(response)
        except HTTPError as exc:
            assert exc.code == status, (path, exc.code, status)

    get("/")
    data = get("/dataset")
    assert data["kind"] == "public_corpus" and data["counts"] == expected and data["consistent"]
    assert data["indexed_passages"] == sum(expected.values()) and len(data["sources"]) == 6
    assert not data["provider_configured"] and data["authorized_corpora"] == []
    for path in ("/docs", "/redoc", "/openapi.json", "/ready", "/health", "/config/", "/.env", "/.git/config",
                 "/library/quran/1/extra"):
        get(path, status=404)
    get("/answer", {}, 404)
    get("/search", {"text": "x" * 9000}, 413)
    for corpus, section in (("quran", 2), ("hadith", 1)):
        topics = get("/library/" + corpus)
        assert len(topics) == (114 if corpus == "quran" else 1)
        assert section in {row["id"] for row in topics}
        base = f"/library/{corpus}/{section}"
        page = get(f"{base}?limit=1")
        assert len(page["items"]) == 1 and page["next_offset"] == 1
        subsequent = get(f"{base}?limit=1&offset=1")
        assert subsequent["items"][0]["id"] != page["items"][0]["id"]
        record = page["items"][0]
        assert all(record[name + "_text"].strip() for name in ("arabic", "urdu", "english"))
        if corpus == "hadith":
            assert all("Publisher explanation" in record["source_notes"][language] for language in QUERIES)
            assert "Publisher authenticity grade" in record["source_notes"]["ar"]
        get(f"{base}?limit=101", status=422)
    get("/library/quran/999", status=404)
    first_record = get("/library/hadith/1?limit=1")["items"][0]
    for corpus, reference in (("quran", "Quran 2:255"), ("hadith", first_record["reference"])):
        exact = get("/search", {"text": reference, "mode": "hybrid", "corpus": corpus})
        assert exact["exact_match"] and len(exact["top_results"]) == 1
        row = exact["top_results"][0]
        assert row["reference"] == reference and row["score"] is None
        assert exact["latency_ms"]["embedding"] == 0
        other = "hadith" if corpus == "quran" else "quran"
        assert not get("/search", {"text": reference, "corpus": other})["top_results"]
    for language, query in QUERIES.items():
        for mode in ("semantic", "lexical", "hybrid"):
            for corpus in ("quran", "hadith", "both"):
                body = {"text": query, "mode": mode, "corpus": corpus, "top_k": 5}
                result = get("/search", body)
                assert result["dataset_kind"] == "public_corpus" and result["mode"] == mode
                hits = result["top_results"]
                assert hits and len(hits) <= 5, (language, mode, corpus, "No bounded evidence")
                assert len({hit["id"] for hit in hits}) == len(hits)
                for hit in hits:
                    assert corpus in ("both", hit["corpus"])
                    prefix = "Quran " if hit["corpus"] == "quran" else "HadeethEnc "
                    assert hit["reference"].startswith(prefix)
                    assert all(hit[name + "_text"].strip() for name in ("arabic", "urdu", "english"))
                print(language, mode, corpus, [row["reference"] for row in hits])
    print(f"Public loopback acceptance passed for {expected}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=argparse.FileType(encoding="utf-8"))
    parser.add_argument("--origin", default="http://127.0.0.1:18081")
    args = parser.parse_args()
    run(args.origin.rstrip("/"), json.load(args.manifest))
