from typing import Literal

from pydantic import BaseModel, Field

from backend.services.public_corpus import Credit

Mode = Literal["semantic", "lexical", "hybrid"]
Corpus = Literal["quran", "hadith", "both"]


class Query(BaseModel):
    text: str = Field(min_length=1, max_length=1024)
    mode: Mode = "hybrid"
    corpus: Corpus = "quran"
    top_k: int = Field(default=5, ge=1, le=20, strict=True)


class VerseResult(BaseModel):
    corpus: Literal["quran"] = "quran"
    id: str
    score: float | None
    reference: str
    quran_id: int
    surah_id: int
    ayah_id: int
    juz_id: int
    surah_type: str
    arabic_text: str
    english_text: str
    urdu_text: str
    surah_name_ar: str
    surah_name_ur: str
    surah_name_en: str
    transliteration: str
    source_notes: dict[str, str] | None = None


class HadithResult(BaseModel):
    corpus: Literal["hadith"]
    id: str
    document_id: int
    source_id: str
    source_reference: str
    chapter_id: int
    reference: str
    score: float | None
    arabic_text: str
    urdu_text: str
    english_text: str
    source_notes: dict[str, str] | None = None


class SearchResponse(BaseModel):
    dataset_kind: Literal["private_research", "fictional_demo", "public_corpus"] = "private_research"
    query: str
    processed_query: str
    mode: Mode
    corpus: Corpus
    top_results: list[VerseResult | HadithResult]
    latency_ms: dict[str, float]
    exact_match: bool = False


class DatasetCounts(BaseModel):
    quran: int
    hadith: int


class DatasetStatus(BaseModel):
    kind: Literal["private_research", "fictional_demo", "public_corpus"] = "private_research"
    collection: str
    indexed_passages: int
    counts: DatasetCounts
    consistent: bool
    authorized_corpora: list[str]
    provider_configured: bool
    sources: list[Credit] | None = None
