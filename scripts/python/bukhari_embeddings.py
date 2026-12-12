"""Validate provenance and build offline, resumable Bukhari vector batches."""
import argparse
import hashlib
import json
import math
import os
import re
import statistics
import time
from collections import Counter
from importlib.metadata import version
from pathlib import Path

from backend.services.embedding_service import (
    MODEL_REVISION, MODEL_SHA, normalize_query, validate_dense, validate_sparse, verify_model_files,
)

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("BUKHARI_DATA_DIR") or ROOT / "local-data/bukhari")
WORK = Path(os.environ.get("BUKHARI_WORK_DIR") or ROOT / ".cache" / "bukhari")
FILES = (
    "H_Canonical/Al_Hadith_Dataset_FINAL.json",
    "H_Canonical/Sahih_Bukhari_HadithAPI.json",
    "H_Preprocessed/Al_Hadith_Dataset_Preprocessed.json",
    "H_Preprocessed/Bukhari_Hadith_Preprocessed_FINAL.jsonl",
)
TEXTS = ("arabic_text", "urdu_text", "english_text")
MARKS = re.compile(r"[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed]")


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def keyed(records, key):
    result = {}
    for row in records:
        value = row[key]
        if value in result:
            raise ValueError(f"Duplicate {key}")
        result[value] = row
    return result


def arabic(text):
    return normalize_query(MARKS.sub("", text).replace("ـ", ""))


def validated(directory=DATA):
    paths = [directory / name for name in FILES]
    canonical, snapshot, intermediate = [
        json.loads(path.read_text(encoding="utf-8-sig")) for path in paths[:3]
    ]
    with paths[3].open(encoding="utf-8-sig") as stream:
        final = keyed((json.loads(line) for line in stream), "hadith_id")
    canonical = keyed(canonical, "hadith_id")
    intermediate = keyed(intermediate, "hadith_id")
    snapshot = keyed(snapshot, "doc_id")
    if not canonical.keys() == intermediate.keys() == final.keys():
        raise ValueError("Refined and preprocessed ID sets differ")
    for qid, row in canonical.items():
        pre = intermediate[qid]
        if any(row[key] != value for key, value in pre.items() if key in row):
            raise ValueError(f"Canonical/preprocessed mismatch: {qid}")
        if {k: v for k, v in pre.items() if k != "arabic_text"} != final[qid]:
            raise ValueError(f"Final JSONL mismatch: {qid}")

    by_number = Counter(str(row["hadith_id"]) for row in snapshot.values())
    allowed = {}
    rejected = {}
    for doc_id, source in snapshot.items():
        number = str(source["hadith_id"])
        if not re.fullmatch("[1-9][0-9]*", number):
            rejected[doc_id] = "compound_or_non_numeric_source_reference"
            continue
        qid = int(number)
        row = canonical.get(qid)
        pre = final.get(qid, {})
        if by_number[number] != 1 or doc_id != f"H_Bukhari_{number}":
            rejected[doc_id] = "ambiguous_source_identity"
        elif not row or any(source[k] != row[k] for k in (*TEXTS, "book", "chapter_id")):
            rejected[doc_id] = "canonical_number_text_or_chapter_mismatch"
        elif not all(row[k].strip() for k in TEXTS) or not all(
            pre.get(key, "").strip() for key in ("normalized_ur", "normalized_en")
        ) or not arabic(row["arabic_text"]):
            rejected[doc_id] = "incomplete_multilingual_text"
        else:
            allowed[qid] = {
                "document_id": qid, "reference": f"Sahih al-Bukhari {number} (HadithAPI)",
                "source_id": doc_id, "source_reference": number, "chapter_id": source["chapter_id"],
                "arabic_text": source["arabic_text"], "urdu_text": source["urdu_text"],
                "english_text": source["english_text"],
                "dense_text": arabic(row["arabic_text"]),
                "sparse_text": " ".join((arabic(row["arabic_text"]), pre["normalized_ur"], pre["normalized_en"])),
            }
    return dict(sorted(allowed.items())), {
        "files_sha256": {name: sha(path) for name, path in zip(FILES, paths)},
        "canonical": len(canonical), "snapshot": len(snapshot), "selected": len(allowed),
        "snapshot_exclusions": rejected, "refined_excluded_ids": sorted(canonical.keys() - allowed.keys()),
        "selected_repeated_text_triples": len(allowed) - len({
            tuple(row[key] for key in TEXTS) for row in allowed.values()
        }),
    }


def lengths(tokenizer, rows):
    return [len(ids) for start in range(0, len(rows), 128)
            for ids in tokenizer(rows[start:start + 128], truncation=False, verbose=False)["input_ids"]]


def describe(values):
    ordered = sorted(values)
    return {"min": ordered[0], "median": statistics.median(ordered),
            "p95": ordered[math.ceil(.95 * len(ordered)) - 1], "max": ordered[-1],
            "over_512": sum(n > 512 for n in values), "over_8192": sum(n > 8192 for n in values)}


def context_plan(items, dense, sparse):
    return [(row, ar, multilingual) for row, ar, multilingual in zip(items, dense, sparse, strict=True)
            if max(ar, multilingual) <= 8192]


def encode(model, rows, max_length):
    dense = model.encode([row["dense_text"] for row in rows], batch_size=len(rows),
                         max_length=max_length, return_dense=True, return_sparse=False,
                         return_colbert_vecs=False)["dense_vecs"]
    sparse = model.encode([row["sparse_text"] for row in rows], batch_size=len(rows),
                          max_length=max_length, return_dense=False, return_sparse=True,
                          return_colbert_vecs=False)["lexical_weights"]
    result = []
    for row, vector, weights in zip(rows, dense, sparse, strict=True):
        vector = [float(value) for value in validate_dense(vector)]
        lexical = validate_sparse([int(i) for i in weights], list(weights.values()))
        result.append({"document_id": row["document_id"], "dense": vector, "sparse": lexical.model_dump()})
    return result


def save_json(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=True), encoding="utf-8")
    temp.replace(path)


def run(args):
    import psutil
    import torch
    from FlagEmbedding import BGEM3FlagModel
    from transformers import AutoTokenizer

    rows, audit = validated(args.data)
    verify_model_files(args.model)
    hashes = dict(MODEL_SHA)
    if args.manifest and json.loads(args.manifest.read_text())["model_files_sha256"] != hashes:
        raise ValueError("Model snapshot does not match the verified checkpoint manifest")
    tokenizer = AutoTokenizer.from_pretrained(args.model, local_files_only=True, trust_remote_code=False)
    items = list(rows.values())
    dense_lengths = lengths(tokenizer, [row["dense_text"] for row in items])
    sparse_lengths = lengths(tokenizer, [row["sparse_text"] for row in items])
    audit["token_lengths"] = {"dense": describe(dense_lengths), "sparse": describe(sparse_lengths)}
    eligible = context_plan(items, dense_lengths, sparse_lengths)
    audit["context_excluded_ids"] = sorted(set(rows) - {row["document_id"] for row, _, _ in eligible})
    items = [row for row, _, _ in eligible]
    sparse_lengths = [sparse for _, _, sparse in eligible]
    max_length = max(512, *(max(dense, sparse) for _, dense, sparse in eligible))
    audit["max_length"] = max_length
    audit["eligible"] = len(items)
    audit["model_files_sha256"] = hashes
    audit["revision"] = MODEL_REVISION
    audit["tokenizer"] = type(tokenizer).__name__
    audit["normalization"] = "Arabic NFC/strip Arabic diacritics and tatweel/fold whitespace; original preprocessed Urdu and English"
    args.output.mkdir(parents=True, exist_ok=True)
    save_json(args.output / "audit.json", audit)
    print(json.dumps({k: v for k, v in audit.items() if k not in ("snapshot_exclusions", "refined_excluded_ids")}), flush=True)
    if args.command == "audit":
        return
    if args.device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA requested but unavailable")
    torch.set_num_threads(4)
    model = BGEM3FlagModel(str(args.model.resolve()), devices=args.device, use_fp16=args.device == "cuda", trust_remote_code=False)
    process = psutil.Process()
    if args.command == "benchmark":
        ranks = sorted(range(len(items)), key=sparse_lengths.__getitem__)
        sample = [items[ranks[(2 * i + 1) * len(ranks) // 48]] for i in range(24)]
        encode(model, sample[:1], max_length)
        for batch in (1, 2, 4):
            start = time.perf_counter()
            for i in range(0, len(sample), batch):
                encode(model, sample[i:i + batch], max_length)
            elapsed = time.perf_counter() - start
            print(json.dumps({"batch": batch, "records": len(sample), "seconds": round(elapsed, 2),
                              "docs_per_second": round(len(sample)/elapsed, 3),
                              "estimated_hours": round(elapsed * len(items) / len(sample) / 3600, 2),
                              "rss_mib": round(process.memory_info().rss / 2**20, 1),
                              "peak_working_set_mib": round(getattr(process.memory_info(), "peak_wset", 0) / 2**20, 1)}), flush=True)
        return

    manifest = {key: audit[key] for key in ("files_sha256", "model_files_sha256", "max_length", "revision", "normalization", "tokenizer", "context_excluded_ids")}
    manifest.update(device=args.device, precision="fp16" if args.device == "cuda" else "fp32",
                    batch=args.batch, selected=len(items), colbert=False)
    path = args.output / "manifest.json"
    manifest["versions"] = {name: version(name) for name in ("FlagEmbedding", "torch", "transformers", "numpy")}
    if path.exists() and json.loads(path.read_text()) != manifest:
        raise ValueError("Resume configuration mismatch; use a new output directory")
    save_json(path, manifest)
    for offset in range(0, len(items), args.batch):
        subset = items[offset:offset + args.batch]
        part = args.output / f"batch-{offset:06}.json"
        if part.exists():
            existing = json.loads(part.read_text())
            if [r["document_id"] for r in existing] != [r["document_id"] for r in subset]:
                raise ValueError("Resume batch ID mismatch")
            for record in existing:
                validate_dense(record["dense"])
                validate_sparse(**record["sparse"])
            continue
        batch_lengths = sparse_lengths[offset:offset + args.batch]
        vectors = (
            [record for row in subset for record in encode(model, [row], max_length)]
            if max(batch_lengths) > 2048 else encode(model, subset, max_length)
        )
        save_json(part, vectors)
        if offset % (args.batch * 50) == 0:
            print(f"Encoded {offset + len(subset)}/{len(items)}", flush=True)


if __name__ == "__main__":
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
    os.environ["TORCH_FORCE_WEIGHTS_ONLY_LOAD"] = "1"
    os.environ.setdefault("HF_HOME", str(ROOT / ".cache/huggingface"))
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("audit", "benchmark", "embed"))
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--output", type=Path, default=WORK)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--batch", type=int, choices=range(1, 17), default=1)
    run(parser.parse_args())
