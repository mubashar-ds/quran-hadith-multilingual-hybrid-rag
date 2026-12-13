import logging
import math
from time import perf_counter

from fastapi import APIRouter, HTTPException, Request
from psycopg2 import Error as PostgresError
from qdrant_client.http.exceptions import ApiException, ResponseHandlingException

from backend.api.models import DatasetCounts, DatasetStatus, Query, SearchResponse
from backend.config.settings import QDRANT_COLLECTION
from backend.services import postgres_service, qdrant_service
from backend.services.embedding_service import normalize_query

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/search", response_model=SearchResponse)
def search_quran(query: Query, request: Request):
    started = perf_counter()
    text = normalize_query(query.text)
    if not text:
        raise HTTPException(422, "Query must contain non-whitespace text")
    encoder = request.app.state.encoder
    if encoder is None:
        raise HTTPException(503, "Local embedding model unavailable")

    stage = "embedding"
    try:
        dense, sparse = encoder.encode(text, query.mode)
        embedded = perf_counter()
        stage = "retrieval"
        points = qdrant_service.search(request.app.state.qdrant, query.mode, dense, sparse, query.top_k, query.corpus)
        retrieved = perf_counter()
        stage = "hydration"
        keys = [(point.payload["corpus"], point.payload["document_id"]) for point in points]
        if len(set(keys)) != len(keys):
            raise ValueError("Duplicate result IDs")
        if any(corpus not in ("quran", "hadith") or query.corpus not in (corpus, "both") for corpus, _ in keys):
            raise ValueError("Unexpected corpus")
        rows = postgres_service.get_verses([doc_id for corpus, doc_id in keys if corpus == "quran"])
        hadith = postgres_service.get_hadith([doc_id for corpus, doc_id in keys if corpus == "hadith"])
        evidence = []
        for point, (corpus, doc_id) in zip(points, keys):
            if corpus == "hadith":
                row = hadith[doc_id]
                if (
                    str(point.id) != qdrant_service.point_id(corpus, doc_id)
                    or any(point.payload[key] != row[key] for key in ("source_id", "source_reference", "reference", "chapter_id"))
                    or not math.isfinite(point.score)
                ):
                    raise ValueError("Mismatched Bukhari evidence")
                evidence.append({**row, "corpus": corpus, "id": str(point.id), "score": point.score})
                continue
            quran_id = doc_id
            row = rows[quran_id]
            reference = f"Quran {row['surah_id']}:{row['ayah_id']}"
            if (
                str(point.id) != qdrant_service.point_id("quran", quran_id)
                or point.payload["corpus"] != "quran"
                or point.payload["reference"] != reference
                or row["source"] != "Quran"
                or any(point.payload[key] != row[key] for key in ("surah_id", "ayah_id", "juz_id", "surah_type"))
                or not all(row[key] for key in ("text_ar", "text_en", "text_ur"))
                or not math.isfinite(point.score)
            ):
                raise ValueError("Invalid or mismatched Quran evidence")
            evidence.append({
                **row, "id": str(point.id), "score": point.score, "reference": reference,
                "arabic_text": row["text_ar"], "english_text": row["text_en"], "urdu_text": row["text_ur"],
            })
    except (ValueError, KeyError, TypeError, RuntimeError, TimeoutError, PostgresError, ApiException, ResponseHandlingException) as exc:
        logger.warning("%s %s failed (%s)", query.corpus, stage, type(exc).__name__)
        raise HTTPException(503, f"{'Quran' if query.corpus == 'quran' else 'Requested corpus'} {stage} unavailable") from None

    finished = perf_counter()
    return SearchResponse(
        dataset_kind=getattr(request.app.state, "dataset_kind", "private_research"),
        query=query.text, processed_query=text, mode=query.mode, corpus=query.corpus, top_results=evidence,
        latency_ms={
            "embedding": (embedded - started) * 1000,
            "retrieval": (retrieved - embedded) * 1000,
            "hydration": (finished - retrieved) * 1000,
            "total": (finished - started) * 1000,
        },
    )


@router.get("/dataset", response_model=DatasetStatus)
def dataset(request: Request):
    state = request.app.state
    try:
        indexed = qdrant_service.count_points(state.qdrant)
        counts = postgres_service.count_passages()
    except (
        AttributeError, KeyError, TypeError, ValueError,
        PostgresError, ApiException, ResponseHandlingException,
    ) as exc:
        logger.warning("dataset status failed (%s)", type(exc).__name__)
        raise HTTPException(503, "Dataset status unavailable") from None
    authorized = sorted(getattr(state, "llm_authorized_corpora", None) or frozenset())
    return DatasetStatus(
        kind=getattr(state, "dataset_kind", "private_research"),
        collection=QDRANT_COLLECTION,
        indexed_passages=indexed,
        counts=DatasetCounts(**counts),
        consistent=indexed == counts["quran"] + counts["hadith"],
        authorized_corpora=authorized,
        provider_configured=getattr(state, "llm", None) is not None,
    )


@router.get("/health")
def health():
    return {"status": "alive"}


@router.get("/ready")
def corpus_ready(request: Request):
    state = request.app.state
    if getattr(state, "encoder", None) is None:
        raise HTTPException(503, "Local embedding model unavailable")
    expected = {
        "quran": qdrant_service.QURAN_EXPECTED_COUNT,
        "hadith": qdrant_service.HADITH_EXPECTED_COUNT,
    }
    try:
        counts = postgres_service.count_passages()
        vector_counts = {
            corpus: state.qdrant.count(
                QDRANT_COLLECTION, count_filter=qdrant_service.FILTERS[corpus], exact=True,
            ).count
            for corpus in expected
        }
        total = qdrant_service.count_points(state.qdrant)
    except (PostgresError, ApiException, ResponseHandlingException) as exc:
        logger.warning("corpus readiness check failed (%s)", type(exc).__name__)
        raise HTTPException(503, "Corpus stores unavailable") from None
    if counts != expected or vector_counts != expected or total != sum(expected.values()):
        raise HTTPException(503, "Authorized corpus import incomplete")
    return {"status": "ready", "counts": counts, "indexed_passages": total}
