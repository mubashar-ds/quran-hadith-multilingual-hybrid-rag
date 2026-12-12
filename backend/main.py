import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from qdrant_client import QdrantClient

from backend.api.answers import router as answers_router
from backend.api.library import router as library_router
from backend.api.routes import router
from backend.config.settings import CORS_ORIGINS, QDRANT_URL
from backend.services.embedding_service import LocalEncoder
from backend.services.llm_service import GroqClient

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
    requested = frozenset(
        name.strip() for name in os.getenv("LLM_AUTHORIZED_CORPORA", "").split(",") if name.strip()
    )
    app.state.llm_authorized_corpora = requested if requested <= {"quran", "hadith"} else frozenset()
    try:
        if app.state.llm_authorized_corpora:
            try:
                app.state.llm = GroqClient.from_env()
            except ValueError:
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


app = FastAPI(title="Quran and Bukhari Retrieval API", version="4.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST"], allow_headers=["Content-Type"],
)
app.include_router(router)
app.include_router(library_router)
app.include_router(answers_router)
