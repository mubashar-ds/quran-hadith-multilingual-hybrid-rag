"""Evaluate real-corpus retrieval over an existing loopback-only API."""
import argparse
import json
import math
import statistics
import ssl
from pathlib import Path
from time import perf_counter
from urllib.parse import urlsplit

import httpx

MODES = ("semantic", "lexical", "hybrid")
K = 5


def score_query(references, labels, complete):
    known = {row["reference"] for row in labels if row["judgment"] == "relevant"}
    if not known:
        raise ValueError("At least one relevant reference is required")
    ranks = [i for i, ref in enumerate(references[:K], start=1) if ref in known]
    return {
        "hit": int(bool(ranks)),
        "rr": 1 / ranks[0] if ranks else 0.0,
        "recall": len(known.intersection(references[:K])) / len(known) if complete else None,
    }


def percentile(values, fraction):
    ordered = sorted(values)
    return ordered[math.ceil(len(ordered) * fraction) - 1]


def summarize(rows):
    output = {}
    for stratum in sorted({row["stratum"] for row in rows}):
        output[stratum] = {}
        for mode in MODES:
            subset = [row for row in rows if row["stratum"] == stratum and row["mode"] == mode]
            if not subset:
                continue
            by_query = {}
            for row in subset:
                by_query.setdefault(row["id"], []).append(row)
            scores = [statistics.mean(r["score"]["rr"] for r in run) for run in by_query.values()]
            hits = [statistics.mean(r["score"]["hit"] for r in run) for run in by_query.values()]
            recall = [
                statistics.mean(r["score"]["recall"] for r in run)
                for run in by_query.values() if run[0]["score"]["recall"] is not None
            ]
            latency = [row["http_ms"] for row in subset]
            output[stratum][mode] = {
                "queries": len(by_query), "requests": len(subset),
                "hit_rate_at_5": statistics.mean(hits), "mrr_at_5": statistics.mean(scores),
                "recall_at_5": statistics.mean(recall) if recall else None,
                "recall_queries": len(recall),
                "http_p50_ms": statistics.median(latency), "http_p95_ms": percentile(latency, .95),
            }
    return output


def evaluate(base, cases, repeats, ca_file):
    target = urlsplit(base)
    if (target.scheme not in {"http", "https"} or target.hostname not in {"127.0.0.1", "localhost", "::1"}
            or target.username or target.password or target.path not in {"", "/"} or target.query or target.fragment):
        raise ValueError("Use a loopback API base URL")
    if repeats < 1:
        raise ValueError("Repeats must be positive")

    def retrieve(case, mode):
        payload = {"text": case["query"], "mode": mode, "corpus": case["corpus"], "top_k": K}
        started = perf_counter()
        response = client.post("/search", json=payload).raise_for_status().json()
        elapsed = (perf_counter() - started) * 1000
        evidence = response["top_results"]
        if case["corpus"] != "both" and any(row["corpus"] != case["corpus"] for row in evidence):
            raise ValueError("API returned evidence outside the requested corpus")
        return [row["reference"] for row in evidence], elapsed

    rows = []
    verify = ssl.create_default_context(cafile=ca_file) if ca_file else True
    with httpx.Client(base_url=base, timeout=25, trust_env=False, verify=verify) as client:
        dataset = client.get("/dataset").raise_for_status().json()
        if (dataset["kind"] != "private_research" or not dataset["consistent"]
                or dataset["counts"] != {"quran": 6236, "hadith": 6963}
                or dataset["indexed_passages"] != 13199):
            raise ValueError("Expected the verified 13,199-passage corpus")
        for mode in MODES:
            retrieve(cases[0], mode)
        for repeat in range(repeats):
            for index, case in enumerate(cases):
                offset = (repeat + index) % len(MODES)
                for mode in MODES[offset:] + MODES[:offset]:
                    references, elapsed = retrieve(case, mode)
                    rows.append({
                        "id": case["id"], "language": case["language"], "corpus": case["corpus"],
                        "stratum": case["stratum"], "mode": mode, "repeat": repeat + 1,
                        "references": references, "http_ms": round(elapsed, 3),
                        "score": score_query(references, case["labels"], case["complete"]),
                    })
    return {"dataset": dataset, "summary": summarize(rows), "runs": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--labels", type=Path, default=Path("docs/retrieval-relevance-v1.json"))
    parser.add_argument("--ca-file")
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--output", type=Path, default=Path(".cache/corpus-retrieval-v1.json"))
    args = parser.parse_args()
    cases = json.loads(args.labels.read_text(encoding="utf-8"))["queries"]
    result = evaluate(args.url, cases, args.repeats, args.ca_file)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], indent=2))
