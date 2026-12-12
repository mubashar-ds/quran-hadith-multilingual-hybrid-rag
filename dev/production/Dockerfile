FROM python:3.11-slim-bookworm AS api
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
RUN groupadd --system app && useradd --system --create-home --gid app app
COPY requirements.txt /tmp/requirements/runtime.txt
COPY dev/production/requirements.txt /tmp/requirements/encoder.txt
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu 'torch==2.10.0+cpu' \
    && pip install --no-cache-dir -r /tmp/requirements/runtime.txt -r /tmp/requirements/encoder.txt \
    && pip check
COPY backend ./backend
COPY scripts/python/serve_fictional_demo.py scripts/python/synthetic_gptoss_e2e.py ./scripts/python/
COPY scripts/sql/quran_postgres_table.sql ./scripts/sql/
USER app
CMD ["python", "-m", "scripts.python.serve_fictional_demo", "--production"]

FROM node:22-bookworm-slim AS frontend
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/public ./public
COPY frontend/src ./src
ENV CI=true REACT_APP_API_URL=/ REACT_APP_FICTIONAL_DEMO=1
RUN npm run build

FROM caddy:2.11.9-alpine AS web
COPY dev/production/Caddyfile /etc/caddy/Caddyfile
COPY --from=frontend /app/build /srv
