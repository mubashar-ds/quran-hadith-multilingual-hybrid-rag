"""Read-only canonical browsing for the existing React library views."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from psycopg2 import Error as PostgresError

from backend.services import postgres_service

def require_research_library(request: Request):
    if getattr(request.app.state, "dataset_kind", None) == "fictional_demo":
        raise HTTPException(404, "Scripture library is unavailable in the fictional demo")


router = APIRouter(prefix="/library", dependencies=[Depends(require_research_library)])
Corpus = Literal["quran", "hadith"]


@router.get("/{corpus}")
def sections(corpus: Corpus):
    try:
        rows = postgres_service.list_sections(corpus)
    except PostgresError:
        raise HTTPException(503, "Corpus library unavailable. Check the database and provision authorized data.") from None
    if not rows:
        raise HTTPException(503, "No authorized corpus records have been loaded.")
    return rows


@router.get("/{corpus}/{section_id}")
def section(
    corpus: Corpus,
    section_id: Annotated[int, Path(ge=1, le=10000)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
):
    try:
        rows = postgres_service.list_passages(corpus, section_id, limit + 1, offset)
        if not rows and offset == 0 and not postgres_service.list_sections(corpus):
            raise HTTPException(503, "No authorized corpus records have been loaded.")
    except PostgresError:
        raise HTTPException(503, "Corpus library unavailable. Check the database and provision authorized data.") from None
    if not rows and offset == 0:
        raise HTTPException(404, "Section not found.")
    return {"items": rows[:limit], "next_offset": offset + limit if len(rows) > limit else None}
