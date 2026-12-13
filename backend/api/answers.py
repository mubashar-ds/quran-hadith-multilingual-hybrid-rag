"""Grounded answer endpoint over the existing search response."""
from time import perf_counter
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict
from starlette.concurrency import run_in_threadpool

from backend.api.models import Query, SearchResponse
from backend.api.routes import search_quran
from backend.services.grounding import InvalidAttribution, matches_answer_script, prepare_context, validate_citations
from backend.services.llm_service import ProviderFailure, Usage

class BoundedAnswerRoute(APIRoute):
    def get_route_handler(self):
        handle = super().get_route_handler()

        async def bounded(request):
            received = 0

            async def receive():
                nonlocal received
                message = await request.receive()
                received += len(message.get("body", b""))
                if received > 8192:
                    raise HTTPException(413, "Answer request body exceeds 8192 bytes")
                return message

            return await handle(Request(request.scope, receive=receive))

        return bounded


router = APIRouter(route_class=BoundedAnswerRoute)
Language = Literal["en", "ar", "ur"]


class AnswerQuery(Query):
    model_config = ConfigDict(extra="forbid")
    answer_language: Language = "en"


class Citation(BaseModel):
    source_id: str
    reference: str
    quote: str


class Claim(Citation):
    text: str
    kind: Literal["source_statement", "synthesis"]
    citations: list[Citation]


class AnswerResponse(BaseModel):
    status: Literal["answered", "abstained", "retrieval_only"]
    reason: str | None
    answer_language: Language
    claims: list[Claim]
    retrieval: SearchResponse
    latency_ms: dict[str, float]
    usage: Usage | None
    model: str | None


@router.post("/answer", response_model=AnswerResponse)
async def answer(query: AnswerQuery, request: Request, http_response: Response):
    started = perf_counter()
    retrieval = await run_in_threadpool(search_quran, query, request)
    state = request.app.state
    provider = getattr(state, "llm", None)
    authorized = getattr(state, "llm_authorized_corpora", frozenset())
    requested = {"quran", "hadith"} if query.corpus == "both" else {query.corpus}
    response = {
        "answer_language": query.answer_language, "retrieval": retrieval,
        "claims": [], "usage": None, "model": None,
    }
    timings = {**retrieval.latency_ms, "generation": 0.0}
    status = "retrieval_only"
    if not retrieval.top_results:
        status, reason = "abstained", "no_evidence"
    elif not requested.issubset(authorized):
        reason = "corpus_not_authorized"
    elif provider is None:
        reason = "provider_not_configured"
    else:
        messages, passages = prepare_context(
            retrieval.query.strip(), query.answer_language, retrieval.top_results,
            fictional=retrieval.dataset_kind == "fictional_demo",
        )
        if not passages:
            status, reason = "abstained", "no_usable_evidence"
        else:
            response["model"] = provider.model
            generating = perf_counter()
            try:
                output = await provider.complete(messages)
                response["usage"] = output.usage
                claims = validate_citations(output.draft, passages)
                if not matches_answer_script(claims, query.answer_language):
                    reason = "invalid_answer_language"
                else:
                    response["claims"] = claims
                    status = output.draft.status
                    reason = "insufficient_evidence" if status == "abstained" else None
            except ProviderFailure as error:
                response["usage"] = error.usage
                reason = str(error)
                if error.retry_after:
                    http_response.headers["Retry-After"] = str(error.retry_after)
            except InvalidAttribution:
                reason = "invalid_attribution"
            except ValueError:
                reason = "invalid_citations"
            finally:
                timings["generation"] = (perf_counter() - generating) * 1000
    timings["total"] = (perf_counter() - started) * 1000
    return AnswerResponse(status=status, reason=reason, latency_ms=timings, **response)
