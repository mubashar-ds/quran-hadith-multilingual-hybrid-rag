"""Verify the public edge with fictional notes. No provider calls or real data."""
import argparse
import json
import re
from collections import Counter
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def run(origin, rate_limit=False):
    def request(path, body=None, content_type="application/json"):
        headers = {"Content-Type": content_type} if body is not None else {}
        request = Request(origin + path, data=body, headers=headers)
        try:
            with urlopen(request, timeout=45) as response:
                return response.status, response.read()
        except HTTPError as exc:
            return exc.code, b""

    status, html = request("/")
    assert status == 200, ("frontend", status)
    asset = re.search(rb'/static/js/[a-zA-Z0-9_.-]+\.js', html)
    assert asset and request(asset.group().decode())[0] == 200, "Frontend bundle unavailable"
    status, body = request("/dataset")
    assert status == 200, ("dataset", status)
    dataset = json.loads(body)
    assert dataset["kind"] == "fictional_demo" and dataset["consistent"]
    assert dataset["indexed_passages"] == 3 and dataset["counts"] == {"quran": 0, "hadith": 3}
    assert dataset["provider_configured"] is False and dataset["authorized_corpora"] == []

    for path in ("/answer", "/library/quran", "/library/hadith", "/docs", "/redoc",
                 "/openapi.json", "/health", "/ready", "/config/", "/.env", "/.git/config",
                 "/srv/models/bge-m3-verified/config.json", asset.group().decode() + ".map"):
        assert request(path)[0] == 404, ("unexpected public GET route", path)
    assert request("/answer", b"{}")[0] == 404
    assert request("/search", b"{}", "text/plain")[0] == 404
    assert request("/search", json.dumps({"text": "A" * 9000}).encode())[0] == 413

    def query(mode):
        return request("/search", json.dumps({
            "text": "Which platform does the blue shuttle depart from?",
            "mode": mode, "corpus": "hadith", "top_k": 3,
        }).encode())

    for mode in ("semantic", "lexical", "hybrid"):
        status, body = query(mode)
        assert status == 200, (mode, status)
        result = json.loads(body)
        assert result["dataset_kind"] == "fictional_demo" and result["mode"] == mode
        hits = result["top_results"]
        assert hits and any(p["reference"] == "Fictional transit note 1" for p in hits), mode
        assert all(p["reference"] in {"Fictional transit note 1", "Fictional transit note 2", "Fictional untrusted note 3"} for p in hits)
    if rate_limit:
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(max_workers=4) as pool:
            counts = Counter(pool.map(lambda _: query("hybrid")[0], range(8)))
        assert set(counts) == {200, 429}, counts
        print(f"Controlled burst returned {counts[200]} successes and {counts[429]} rate-limit responses.")
    print("Fictional dataset, three search modes, frontend, 404 allowlist and 413 body limit passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", default="http://127.0.0.1:18080")
    parser.add_argument("--rate-limit", action="store_true", help="Run a small local-only concurrency check.")
    args = parser.parse_args()
    run(args.origin.rstrip("/"), args.rate_limit)
