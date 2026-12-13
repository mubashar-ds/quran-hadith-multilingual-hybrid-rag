import logging
import os
import sqlite3
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path
from time import monotonic

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from qdrant_client import QdrantClient

from backend.api.answers import router as answers_router
from backend.api.library import router as library_router
from backend.api.routes import router
from backend.config.settings import CORS_ORIGINS, QDRANT_URL
from backend.services.embedding_service import LocalEncoder
from backend.services.llm_service import GroqClient
from backend.services.public_corpus import installed_release, read_release

ROOT = Path(__file__).resolve().parents[1]


@asynccontextmanager
async def lifespan(app):
    default_dir = ROOT / "local-data" / "model"
    model_dir = Path(os.getenv("BGE_M3_MODEL_DIR") or default_dir)
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
    os.environ["TORCH_FORCE_WEIGHTS_ONLY_LOAD"] = "1"
    os.environ.setdefault("HF_HOME", str(ROOT / ".cache" / "huggingface"))
    app.state.qdrant = QdrantClient(url=QDRANT_URL, timeout=5, check_compatibility=False)
    app.state.llm = None
    public_manifest = os.getenv("RAG_PUBLIC_MANIFEST")
    if public_manifest:
        release, digest = read_release(Path(public_manifest))
        if installed_release() != [digest]:
            raise RuntimeError("The public stores have not been verified for this release")
        app.state.public_release = release
        app.state.dataset_kind = "public_corpus"
    requested = frozenset(
        name.strip() for name in os.getenv("LLM_AUTHORIZED_CORPORA", "").split(",") if name.strip()
    )
    corpus_mode = os.getenv("RAG_CORPUS_MODE") == "1"
    generation_enabled = not public_manifest and (not corpus_mode or os.getenv("RAG_CORPUS_GENERATION") == "1")
    app.state.llm_authorized_corpora = (
        requested if generation_enabled and requested <= {"quran", "hadith"} else frozenset()
    )
    try:
        if app.state.llm_authorized_corpora:
            try:
                app.state.llm = GroqClient.from_env()
            except (ValueError, sqlite3.Error):
                logging.getLogger(__name__).warning("Invalid hosted LLM settings")
        try:
            app.state.encoder = LocalEncoder(model_dir)
        except (OSError, RuntimeError, ValueError, ImportError) as exc:
            logging.getLogger(__name__).error("Local BGE-M3 initialization failed (%s)", type(exc).__name__)
            app.state.encoder = None
        yield
    finally:
        try:
            if app.state.llm is not None:
                await app.state.llm.close()
        finally:
            app.state.qdrant.close()


def install_public_limits(application):
    recent_requests = deque()
    active = 0

    @application.middleware("http")
    async def limit_search(request, call_next):
        nonlocal active
        path = request.scope["path"]
        search = request.method == "POST" and path in {"/search", "/answer"}
        library = bool(os.getenv("RAG_PUBLIC_MANIFEST")) and request.method == "GET" and path.startswith("/library/")
        if not (search or library):
            return await call_next(request)

        now = monotonic()
        while recent_requests and now - recent_requests[0] >= 60:
            recent_requests.popleft()
        if active >= 2 or len(recent_requests) >= 30:
            return JSONResponse(
                {"detail": "The retrieval service is busy. Try again shortly."},
                status_code=429, headers={"Retry-After": "5"},
            )

        active += 1
        recent_requests.append(now)
        try:
            return await call_next(request)
        finally:
            active -= 1


app = FastAPI(title="Quran and Bukhari Retrieval API", version="4.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST"], allow_headers=["Content-Type"],
)
app.include_router(router)
app.include_router(library_router)
app.include_router(answers_router)
if os.getenv("RAG_CORPUS_MODE") == "1":
    install_public_limits(app)
