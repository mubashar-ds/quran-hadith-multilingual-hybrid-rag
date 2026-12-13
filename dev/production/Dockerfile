FROM python:3.11-slim-bookworm AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
RUN groupadd --system app && useradd --system --create-home --gid app app \
    && install -d -m 0700 -o app -g app /home/app/llm-quota
COPY requirements.txt /tmp/requirements/runtime.txt
COPY backend ./backend
COPY scripts/python/serve_fictional_demo.py scripts/python/synthetic_gptoss_e2e.py ./scripts/python/
COPY scripts/sql/quran_postgres_table.sql ./scripts/sql/
CMD ["python", "-m", "scripts.python.serve_fictional_demo", "--production"]

FROM runtime AS api
COPY dev/production/requirements.txt /tmp/requirements/encoder.txt
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu 'torch==2.10.0+cpu' \
    && pip install --no-cache-dir -r /tmp/requirements/runtime.txt -r /tmp/requirements/encoder.txt \
    && pip check
USER app

FROM runtime AS public-api
COPY dev/production/requirements-public.txt /tmp/requirements/public.txt
RUN pip install --no-cache-dir --timeout 120 --index-url https://download.pytorch.org/whl/cpu 'torch==2.13.0+cpu'
RUN pip install --no-cache-dir --timeout 90 -r /tmp/requirements/public.txt && pip check
COPY scripts/python/quran_postgresql_ingestion.py scripts/python/quran_qdrant_ingestion.py \
    scripts/python/bukhari_ingestion.py scripts/python/bukhari_embeddings.py \
    scripts/python/import_public_corpus.py ./scripts/python/
USER app

FROM api AS corpus-api
USER root
RUN pip install --no-cache-dir 'fastapi==0.162.1' 'starlette==1.10.0' && pip check
COPY scripts/python/quran_postgresql_ingestion.py scripts/python/quran_qdrant_ingestion.py \
    scripts/python/bukhari_ingestion.py scripts/python/bukhari_embeddings.py \
    scripts/python/import_authorized_corpus.py ./scripts/python/
USER app

FROM node:22-bookworm-slim AS frontend
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/public ./public
COPY frontend/src ./src
ARG FICTIONAL_DEMO=1
ARG RETRIEVAL_ONLY=0
ENV REACT_APP_RETRIEVAL_ONLY=${RETRIEVAL_ONLY}
ENV CI=true REACT_APP_API_URL=/ REACT_APP_FICTIONAL_DEMO=${FICTIONAL_DEMO}
RUN npm run build

FROM qdrant/qdrant:v1.16.3 AS public-qdrant
RUN mkdir -p /qdrant/storage /qdrant/snapshots && chown 10001:10001 /qdrant/storage /qdrant/snapshots
USER 10001:10001

FROM caddy:2.11.9-alpine AS web
ARG CADDY_CONFIG=dev/production/Caddyfile
COPY ${CADDY_CONFIG} /etc/caddy/Caddyfile
COPY --from=frontend /app/build /srv
