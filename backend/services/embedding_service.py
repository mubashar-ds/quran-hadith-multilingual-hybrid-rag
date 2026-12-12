import os
import math
import unicodedata
from hashlib import file_digest
from pathlib import Path
from threading import Lock

from qdrant_client.models import SparseVector

DIMENSION = 1024
MODEL_REVISION = "5617a9f61b028005a4858fdac845db406aefb181"

MODEL_SHA = {
    'colbert_linear.pt': '19bfbae397c2b7524158c919d0e9b19393c5639d098f0a66932c91ed8f5f9abb',
    'config.json': '26159e7ad065073448460117eb24b7a4572f6f4e78eadff65dc0a11c052449fa',
    'pytorch_model.bin': 'b5e0ce3470abf5ef3831aa1bd5553b486803e83251590ab7ff35a117cf6aad38',
    'sentencepiece.bpe.model': 'cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865',
    'sparse_linear.pt': '45c93804d2142b8f6d7ec6914ae23a1eee9c6a1d27d83d908a20d2afb3595ad9',
    'special_tokens_map.json': '8c785abebea9ae3257b61681b4e6fd8365ceafde980c21970d001e834cf10835',
    'tokenizer.json': '21106b6d7dab2952c1d496fb21d5dc9db75c28ed361a05f5020bbba27810dd08',
    'tokenizer_config.json': 'a62b2b6784f990259fddef5f16388693a8043be4f69179e6a5257eeb3f9abac4',
}


def verify_model_files(model_dir: Path):
    # Transformers can prefer additional checkpoint files over the pinned .bin.
    if not model_dir.is_dir():
        raise FileNotFoundError("The local BGE-M3 checkpoint is unavailable")
    if any(model_dir.glob("*.safetensors")) or any(model_dir.glob("*.index.json")) or (
        model_dir / "adapter_config.json"
    ).exists() or (model_dir / "added_tokens.json").exists():
        raise ValueError("Unexpected alternate checkpoint or tokenizer files")
    for name, digest in MODEL_SHA.items():
        with (model_dir / name).open("rb") as stream:
            actual = file_digest(stream, "sha256").hexdigest()
        if actual != digest:
            raise ValueError("Local BGE-M3 file failed verification")


def normalize_query(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


def validate_dense(values) -> list[float]:
    if len(values) != DIMENSION or not all(math.isfinite(x) for x in values) or not any(x != 0 for x in values):
        raise ValueError("Expected a finite nonzero 1024-dimensional dense vector")
    return list(values)


def validate_sparse(indices, values, vocabulary_size: int = 250002) -> SparseVector:
    if (
        not indices or len(indices) != len(values) or len(set(indices)) != len(indices)
        or any(type(i) is not int or not 0 <= i < vocabulary_size for i in indices)
        or any(not math.isfinite(x) or x <= 0 for x in values)
    ):
        raise ValueError("Expected unique vocabulary indices and aligned positive sparse weights")
    pairs = sorted(zip(indices, values))
    return SparseVector(indices=[i for i, _ in pairs], values=[v for _, v in pairs])


class LocalEncoder:
    def __init__(self, model_dir: Path):
        import torch
        from FlagEmbedding import BGEM3FlagModel

        verify_model_files(model_dir)
        torch.set_num_threads(int(os.getenv("BGE_M3_THREADS", "4")))
        self.model = BGEM3FlagModel(
            str(model_dir.resolve()), devices="cpu", use_fp16=False,
            trust_remote_code=False,
        )
        self.lock = Lock()

    def encode(self, query: str, mode: str):
        if not self.lock.acquire(timeout=5):
            raise TimeoutError("The local encoder is busy")
        try:
            result = self.model.encode(
                query, max_length=512, return_dense=mode != "lexical",
                return_sparse=mode != "semantic", return_colbert_vecs=False,
            )
            dense = validate_dense(result["dense_vecs"]) if mode != "lexical" else None
            sparse = None
            if mode != "semantic":
                weights = result["lexical_weights"]
                sparse = validate_sparse(
                    [int(i) for i in weights], list(weights.values()), len(self.model.tokenizer)
                )
            return dense, sparse
        finally:
            self.lock.release()
