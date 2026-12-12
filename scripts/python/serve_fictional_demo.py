"""Fictional demo with isolated local or Compose database settings."""
import asyncio
import json
import os
import sys
from collections import deque
from contextlib import asynccontextmanager, closing
from pathlib import Path
from time import monotonic, sleep

from psycopg2 import OperationalError

import uvicorn
from dotenv import dotenv_values
from fastapi.responses import JSONResponse
from qdrant_client import models

PRODUCTION = __name__ == "__main__" and sys.argv[1:] == ["--production"]

# Override inherited settings before importing the application.
if __name__ == "__main__":
    os.environ.update(
        POSTGRES_HOST="postgres" if PRODUCTION else "127.0.0.1",
        POSTGRES_PORT="5432" if PRODUCTION else "55469", POSTGRES_USER="synthetic_phase5_demo",
        POSTGRES_DB="fictional_demo" if PRODUCTION else "postgres",
        QDRANT_URL="http://qdrant:6333" if PRODUCTION else "http://127.0.0.1:16369",
        QDRANT_COLLECTION="fictional_transit_demo_v1", LLM_AUTHORIZED_CORPORA="",
    )

from backend.main import app
from backend.services import postgres_service as pg, qdrant_service as q
from backend.services.llm_service import GroqClient, PRIMARY_MODEL, ProviderFailure
from scripts.python.synthetic_gptoss_e2e import CASES, NOTES, payload_for

QUESTIONS = {case["question"] for case in CASES}
TRUSTED = {note["reference"]: {note[f"{lang}_text"] for lang in ("english", "arabic", "urdu")} for note in NOTES}


class FictionalProvider(GroqClient):
    async def complete(self, messages):
        payload = json.loads(messages[1]["content"])
        if payload["question"] not in QUESTIONS or not payload["evidence"] or any(
            item["text"] not in TRUSTED.get(item["reference"], set()) for item in payload["evidence"]
        ):
            raise ProviderFailure("synthetic_scope_rejected")
        return await super().complete(messages)


def load_fixture(state):
    for _ in range(20):
        try:
            with closing(pg.connect()):
                break
        except OperationalError:
            sleep(1)
    else:
        raise RuntimeError("Isolated demo PostgreSQL is unavailable")
    with closing(pg.connect()) as conn, conn, conn.cursor() as cur:
        cur.execute("SELECT current_user")
        if cur.fetchone()[0] != "synthetic_phase5_demo":
            raise RuntimeError("Demo PostgreSQL role is not isolated")
        cur.execute((Path(__file__).resolve().parents[2] / "scripts/sql/quran_postgres_table.sql").read_text())
        cur.execute("SELECT count(*) FROM quran_ayah")
        if cur.fetchone()[0]:
            raise RuntimeError("Demo database contains non-fixture records")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS bukhari_hadith (
                document_id int PRIMARY KEY, source_id text, source_reference text, reference text,
                chapter_id int, arabic_text text, urdu_text text, english_text text
            )
        """)
        for note in NOTES:
            cur.execute(
                f"INSERT INTO bukhari_hadith ({pg.HADITH_SELECT}) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (document_id) DO NOTHING", tuple(note[key] for key in pg.HADITH_COLUMNS),
            )
        cur.execute(f"SELECT {pg.HADITH_SELECT} FROM bukhari_hadith ORDER BY document_id")
        if cur.fetchall() != [tuple(note[key] for key in pg.HADITH_COLUMNS) for note in NOTES]:
            raise RuntimeError("Demo database does not contain exactly the fictional fixture")

    client = state.qdrant
    if state.encoder is None:
        raise RuntimeError("The verified BGE-M3 checkpoint is unavailable")
    if not client.collection_exists(q.QDRANT_COLLECTION):
        client.create_collection(
            q.QDRANT_COLLECTION,
            vectors_config={"dense": models.VectorParams(size=1024, distance=models.Distance.COSINE)},
            sparse_vectors_config={"sparse": models.SparseVectorParams()},
        )
    existing = client.count(q.QDRANT_COLLECTION, exact=True).count
    if existing == len(NOTES):
        ids = [q.point_id("hadith", note["document_id"]) for note in NOTES]
        stored = client.retrieve(q.QDRANT_COLLECTION, ids=ids, with_payload=True)
        if {str(point.id): point.payload for point in stored} == dict(zip(ids, map(payload_for, NOTES))):
            return
    if existing:
        raise RuntimeError("Demo collection does not match the fictional fixture")

    points = []
    for note in NOTES:
        dense, sparse = state.encoder.encode(" ".join(
            note[f"{lang}_text"] for lang in ("english", "arabic", "urdu")
        ), "hybrid")
        points.append(models.PointStruct(
            id=q.point_id("hadith", note["document_id"]), vector={"dense": dense, "sparse": sparse},
            payload=payload_for(note),
        ))
    client.upsert(q.QDRANT_COLLECTION, points, wait=True)
    if client.count(q.QDRANT_COLLECTION, exact=True).count != len(NOTES):
        raise RuntimeError("Demo vector store is not isolated")


base_lifespan = app.router.lifespan_context


@asynccontextmanager
async def demo_lifespan(application):
    async with base_lifespan(application):
        state = application.state
        await asyncio.to_thread(load_fixture, state)
        state.dataset_kind = "fictional_demo"
        q.HADITH_EXPECTED_COUNT = len(NOTES)
        config = os.environ if PRODUCTION else dotenv_values(
            Path(__file__).resolve().parents[2] / "backend/.env"
        )
        key = (config.get("LLM_API_KEY") or "").strip()
        if key and os.getenv("LLM_FREE_PLAN_CONFIRMED") == "1":
            state.llm = FictionalProvider(
                key, PRIMARY_MODEL,
                request_budget=min(100, int(config.get("LLM_DAILY_REQUESTS") or "100")),
                token_budget=min(100000, int(config.get("LLM_DAILY_TOKENS") or "100000")),
            )
            state.llm_authorized_corpora = frozenset({"hadith"})
        yield


def install_public_limits(application):
    recent_requests = deque()
    active = 0

    @application.middleware("http")
    async def limit_search(request, call_next):
        nonlocal active
        if request.method != "POST" or request.scope["path"] not in {"/search", "/answer"}:
            return await call_next(request)

        now = monotonic()
        while recent_requests and now - recent_requests[0] >= 60:
            recent_requests.popleft()
        if active >= 2 or len(recent_requests) >= 30:
            return JSONResponse(
                {"detail": "The demo is busy. Try again shortly."},
                status_code=429, headers={"Retry-After": "5"},
            )

        active += 1
        recent_requests.append(now)
        try:
            return await call_next(request)
        finally:
            active -= 1


if __name__ == "__main__":
    app.router.lifespan_context = demo_lifespan
    if PRODUCTION:
        install_public_limits(app)
    uvicorn.run(
        app, host="0.0.0.0" if PRODUCTION else "127.0.0.1",
        port=8000 if PRODUCTION else 8001, access_log=False, workers=1,
    )
