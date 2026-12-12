"""Measure local BGE-M3 inference without an external inference service."""

import argparse
import hashlib
import json
import math
import os
import re
import statistics
from importlib.metadata import version
from pathlib import Path
from time import perf_counter, process_time

import numpy as np
import psutil
import torch
from FlagEmbedding import BGEM3FlagModel


QUERIES = {
    "ar": "ما فضل الصبر؟",
    "ur": "صبر کی فضیلت کیا ہے؟",
    "en": "What does the Quran say about patience?",
}
SAMPLE_IDS = {1, 255, 6236}


def validate(result, vocabulary_size):
    dense = result["dense_vecs"]
    sparse = result["lexical_weights"]
    if dense.shape != (1024,) or not np.isfinite(dense).all() or not np.any(dense):
        raise ValueError("Invalid dense vector")
    if not sparse or any(
        not str(index).isdigit()
        or not 0 <= int(index) < vocabulary_size
        or not math.isfinite(weight)
        or weight <= 0
        for index, weight in sparse.items()
    ):
        raise ValueError("Invalid learned sparse vector")
    if len({int(index) for index in sparse}) != len(sparse):
        raise ValueError("Duplicate learned sparse index")
    return dense, sparse


def sample_records(path, key):
    found = {}
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            record = json.loads(line)
            if record[key] in SAMPLE_IDS:
                found[record[key]] = record
                if len(found) == len(SAMPLE_IDS):
                    break
    if set(found) != SAMPLE_IDS:
        raise ValueError(f"Missing sample IDs in {path.name}")
    return found


def compare_documents(model, preprocessed, embeddings):
    documents = sample_records(preprocessed, "quran_id")
    reference = sample_records(embeddings, "id")
    comparisons = []
    for document_id, document in documents.items():
        arabic = document["normalized_ar"]
        joined = " ".join(document[key] for key in (
            "normalized_ar", "normalized_ur", "normalized_en"
        ))
        dense = model.encode(arabic, return_dense=True, return_sparse=False,
                             return_colbert_vecs=False)["dense_vecs"]
        sparse = model.encode(joined, return_dense=False, return_sparse=True,
                              return_colbert_vecs=False)["lexical_weights"]
        old_dense = np.asarray(reference[document_id]["vector"]["dense"])
        old_sparse = reference[document_id]["vector"]["sparse"]
        old_indices = set(old_sparse["indices"])
        new_indices = {int(index) for index in sparse}
        comparisons.append({
            "id": document_id,
            "dense_cosine": float(np.dot(dense, old_dense)
                                  / (np.linalg.norm(dense) * np.linalg.norm(old_dense))),
            "sparse_shared_indices": len(old_indices & new_indices),
            "sparse_union_indices": len(old_indices | new_indices),
        })
    return comparisons


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model_dir", type=Path, help="Verified local BAAI/bge-m3 snapshot")
    parser.add_argument("--revision", required=True)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--preprocessed", type=Path)
    parser.add_argument("--embeddings", type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.revision):
        parser.error("--revision must be a full commit SHA")
    if not args.model_dir.is_dir() or min(args.threads, args.repeats) < 1:
        parser.error("A local model directory and positive thread and repeat counts are required")
    if bool(args.preprocessed) != bool(args.embeddings):
        parser.error("Provide both sample inputs or neither")

    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["TORCH_FORCE_WEIGHTS_ONLY_LOAD"] = "1"
    os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
    torch.set_num_threads(args.threads)
    process = psutil.Process()
    mib = 1024 ** 2
    memory_before = process.memory_info().rss
    start = perf_counter()
    model = BGEM3FlagModel(str(args.model_dir.resolve()), use_fp16=False, devices="cpu")
    load_ms = (perf_counter() - start) * 1000
    memory_loaded = process.memory_info().rss
    parameter = next(model.model.parameters())
    if parameter.device.type != "cpu" or parameter.dtype != torch.float32:
        raise ValueError("Benchmark requires CPU FP32 model weights")

    lengths = {
        language: len(model.tokenizer.encode(query))
        for language, query in QUERIES.items()
    }

    def measure(query):
        start = perf_counter()
        cpu_start = process_time()
        result = model.encode(query, return_dense=True, return_sparse=True,
                              return_colbert_vecs=False)
        elapsed = perf_counter() - start
        cpu_elapsed = process_time() - cpu_start
        dense, sparse = validate(result, len(model.tokenizer))
        return {"ms": round(elapsed * 1000, 3), "cpu_ms": round(cpu_elapsed * 1000, 3),
                "dimension": dense.size, "sparse_entries": len(sparse)}

    cold = measure(QUERIES["ar"])
    languages = {}
    for language, query in QUERIES.items():
        measurements = [measure(query) for _ in range(args.repeats)]
        latencies = sorted(item["ms"] for item in measurements)
        languages[language] = {
            "tokens_with_special_tokens": lengths[language],
            "dimension": measurements[-1]["dimension"],
            "sparse_entries": measurements[-1]["sparse_entries"],
            "median_ms": statistics.median(latencies),
            "p95_nearest_rank_ms": latencies[math.ceil(0.95 * len(latencies)) - 1],
            "mean_process_cpu_ms": round(statistics.mean(item["cpu_ms"] for item in measurements), 3),
        }

    with (args.model_dir / "tokenizer.json").open("rb") as tokenizer_file:
        tokenizer_digest = hashlib.file_digest(tokenizer_file, "sha256").hexdigest()

    output = {
        "model": "BAAI/bge-m3",
        "revision": args.revision,
        "tokenizer": type(model.tokenizer).__name__,
        "tokenizer_sha256": tokenizer_digest,
        "versions": {name: version(name) for name in (
            "FlagEmbedding", "torch", "transformers", "numpy", "psutil"
        )},
        "device": str(parameter.device),
        "dtype": str(parameter.dtype),
        "torch_threads": torch.get_num_threads(),
        "cuda_available": torch.cuda.is_available(),
        "load_ms": round(load_ms, 3),
        "cold_language": "ar",
        "cold": cold,
        "warm_repeats": args.repeats,
        "warm": languages,
        "rss_before_mib": round(memory_before / mib, 1),
        "rss_loaded_mib": round(memory_loaded / mib, 1),
        "rss_after_queries_mib": round(process.memory_info().rss / mib, 1),
    }
    if args.preprocessed:
        output["document_samples"] = compare_documents(model, args.preprocessed, args.embeddings)
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
