"""Prepare the private, minimal Colab input archive from the local source audit."""
import json
from collections import Counter
from zipfile import ZipFile, ZIP_DEFLATED
from scripts.python.bukhari_embeddings import ROOT, WORK, validated, sha

def main():
    rows, actual = validated()
    audit = json.loads((WORK / "audit.json").read_text())
    if actual["files_sha256"] != audit["files_sha256"] or actual["snapshot_exclusions"] != audit["snapshot_exclusions"]:
        raise ValueError("Source files or reference decisions differ from Phase 3B")
    if Counter(actual["snapshot_exclusions"].values()) != {"compound_or_non_numeric_source_reference": 290, "canonical_number_text_or_chapter_mismatch": 19}:
        raise ValueError("Unexpected snapshot exclusions")
    excluded = audit["context_excluded_ids"]
    if excluded != [2661, 4141, 4418, 4750]:
        raise ValueError("Unexpected context exclusions")
    selected = [{k: row[k] for k in ("document_id", "dense_text", "sparse_text")} for i,row in rows.items() if i not in excluded]
    if len(selected) != 6963:
        raise ValueError("Unexpected eligible record count")
    meta = {k:audit[k] for k in ("files_sha256","model_files_sha256","max_length","revision","normalization","tokenizer","context_excluded_ids")}
    path = WORK / "bukhari-input.zip"
    path.parent.mkdir(exist_ok=True, parents=True)
    from zipfile import ZipInfo
    with ZipFile(path.with_suffix(".tmp"), "w") as archive:
        def add(name, data):
            archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
        add("rows.json", json.dumps(selected, ensure_ascii=False).encode())
        add("input.json", json.dumps(meta).encode())
        for name in ("scripts/python/bukhari_embeddings.py","backend/services/embedding_service.py"):
            add(name, (ROOT/name).read_text(encoding="utf-8").encode())
    path.with_suffix(".tmp").replace(path)
    print(path.name, path.stat().st_size, sha(path))

if __name__ == "__main__":
    main()
