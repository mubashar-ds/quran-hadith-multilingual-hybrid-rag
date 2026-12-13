"""Operator-approved public corpus metadata. No history or publisher API access."""
import hashlib
from contextlib import closing
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.services.postgres_service import connect

PUBLIC_DB = "public_scripture"
PUBLIC_USER = "public_reader"
PUBLIC_COLLECTION = "public_quran_hadith_v1"


class Credit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    corpus: Literal["quran", "hadith"]
    language: Literal["ar", "en", "ur"]
    label: str = Field(min_length=1, max_length=160)
    version: str = Field(min_length=1, max_length=80)
    url: str = Field(min_length=1, max_length=260)
    notice: str = Field(min_length=1, max_length=8000)

    @field_validator("url")
    @classmethod
    def publisher_url(cls, value):
        parsed = urlsplit(value)
        if parsed.scheme != "https" or parsed.netloc not in {"tanzil.net", "quranenc.com", "hadeethenc.com"}:
            raise ValueError("Use the official publisher HTTPS URL")
        return value


class PublicRelease(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quran: Literal[6236]
    hadith: int = Field(ge=1, le=10000, strict=True)
    model_revision: str
    sources: list[Credit] = Field(min_length=6, max_length=6)
    files: dict[str, str]

    def counts(self):
        return {"quran": self.quran, "hadith": self.hadith}


def read_release(path: Path):
    from backend.services.embedding_service import MODEL_REVISION

    with path.open("rb") as handle:
        raw = handle.read(65537)
    if len(raw) > 65536:
        raise ValueError("Public release manifest is too large")
    release = PublicRelease.model_validate_json(raw)
    hosts = {
        ("quran", "ar"): "tanzil.net", ("quran", "en"): "quranenc.com", ("quran", "ur"): "quranenc.com",
        **{("hadith", language): "hadeethenc.com" for language in ("ar", "en", "ur")},
    }
    credits = {(c.corpus, c.language): urlsplit(c.url).netloc for c in release.sources}
    required = {"quran.json", "hadith.json", "quran-vectors.jsonl", "hadith-vectors.jsonl"}
    if credits != hosts or release.model_revision != MODEL_REVISION or release.files.keys() != required:
        raise ValueError("Public release source, model, or input inventory differs from the supported profile")
    if any(len(h) != 64 or any(c not in "0123456789abcdef" for c in h) for h in release.files.values()):
        raise ValueError("Public release requires SHA-256 checksums")
    return release, hashlib.sha256(raw).hexdigest()


def installed_release():
    with closing(connect()) as conn, conn.cursor() as cursor:
        cursor.execute("SELECT sha256 FROM public_corpus_release")
        return [row[0] for row in cursor.fetchall()]
