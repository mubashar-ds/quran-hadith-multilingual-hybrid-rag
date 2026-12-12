# Persistent local configuration

This guide covers the owner-managed local stack. It contains no credentials and does not read the
owner's private files. Keep `backend/.env`, `frontend/.env.local`, corpus inputs, model weights,
generated vectors and Docker volumes outside the tracked source tree.

## Configuration files

| File | Purpose | Tracked? |
| --- | --- | --- |
| `backend/.env` | Database password, loopback ports, local model path, CORS, optional generation settings. Create it from `backend/.env.example`. | No, ignored |
| `frontend/.env.local` | Browser-facing `REACT_APP_API_URL`. Create it from `frontend/.env.example`. | No, ignored |
| `.env.example` files | Safe placeholders only. | Yes |
| `dev/docker-compose.yml` | Local PostgreSQL and Qdrant services with named volumes. | Yes |

Do not copy a private `.env` into a notebook, report, commit or chat. Use placeholders in shared
documentation and keep the real values in the ignored files or an operating-system secret store.

## Required local settings

`backend/.env` should contain fresh local values:

```dotenv
POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=55432
POSTGRES_DB=quran_hadith_release
POSTGRES_USER=retrieval
POSTGRES_PASSWORD=<private local password>
QDRANT_URL=http://127.0.0.1:16333
QDRANT_COLLECTION=islamic_passages_v1
QDRANT_HTTP_PORT=16333
QDRANT_GRPC_PORT=16334
CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
BGE_M3_MODEL_DIR=<absolute path to the verified external BGE-M3 snapshot>
```

Leave hosted generation off until the corpus and provider terms are reviewed:

```dotenv
LLM_AUTHORIZED_CORPORA=
LLM_MODEL=openai/gpt-oss-20b
LLM_API_KEY=
LLM_FREE_PLAN_CONFIRMED=0
LLM_DAILY_REQUESTS=100
LLM_DAILY_TOKENS=100000
```

The API remains usable for retrieval with an empty key. `/dataset` reports aggregate indexed and
canonical counts, the configured collection name, and whether generation is configured and authorized.
It does not return corpus text.

## Start and preserve the local stores

Use one explicit Compose project name. The named volumes survive `stop`, `restart` and normal
`down`; do not pass `-v` unless a deliberate, approved database reset is intended.

```powershell
docker compose -p retrieval-dev --env-file backend/.env -f dev/docker-compose.yml up -d
docker compose -p retrieval-dev --env-file backend/.env -f dev/docker-compose.yml ps
```

Inspect the persistent volumes without printing secrets:

```powershell
docker volume ls --filter name=retrieval-dev
docker compose -p retrieval-dev --env-file backend/.env -f dev/docker-compose.yml stop
```

The first start initializes PostgreSQL and Qdrant. Subsequent starts reuse
`retrieval-dev_pg_data` and `retrieval-dev_qdrant_data`. Do not recreate a collection or re-import
vectors merely to restart the application. Back up volumes separately if the owner requires them.

## Start the API

Put the verified local model path in `backend/.env` or export it for the shell. The startup path
checks the eight pinned checkpoint files before loading BGE-M3.

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --env-file backend/.env --host 127.0.0.1 --port 8000 --workers 1
```

Check liveness and active-dataset labeling:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/dataset
```

Expected `/dataset` fields include `indexed_passages`, `counts.quran`, `counts.hadith`,
`consistent`, `authorized_corpora` and `provider_configured`. A 503 with
`Dataset status unavailable` means one of the local stores cannot answer the aggregate query.

## Start the browser workbench

```powershell
Copy-Item frontend/.env.example frontend/.env.local
# Edit frontend/.env.local only if the API is not on http://127.0.0.1:8000.
Push-Location frontend
npm start
Pop-Location
```

Create React App reads `frontend/.env.local` at start and after a restart. Do not put the API key in
this file; the browser never receives it.

## Hosted generation

The browser sends a query to the local API. The API retrieves and hydrates evidence locally. If
hosted generation is disabled or unavailable, the response keeps the retrieved evidence and reports
`retrieval_only`. Enabling the provider requires all of the following:

1. Written authorization for the exact corpus being processed externally.
2. A reviewed provider data-handling decision.
3. `LLM_API_KEY` stored privately and `LLM_FREE_PLAN_CONFIRMED=1` only for a free plan.
4. `LLM_AUTHORIZED_CORPORA` set only to the authorized corpus names.
5. An API restart so the startup configuration is re-read.

Authorization is operator-side and is never granted by a browser request. The safe isolated
provider smoke test is in [Grounded answers](GROUNDED_ANSWERS.md#isolated-synthetic-end-to-end-smoke-test).

## Keeping configuration persistent

- Keep the same `--env-file backend/.env` path and Compose project name across restarts.
- Keep the named volumes; do not delete them during routine source changes.
- Keep the verified model snapshot at the absolute path in `BGE_M3_MODEL_DIR`.
- Keep `frontend/.env.local` in place for the local API URL.
- Re-run `/dataset` after any ingestion or configuration change.
- Treat a changed Postgres password in `.env` differently from an already-initialized role password;
  rotating the file alone does not change the role inside an existing volume.

## Resume the verified private research stack

Open PowerShell in the release workspace. Start the existing containers if stopped and launch the API using the persisted ignored configuration. This uses the existing PostgreSQL port 5432 and Qdrant port 6333. Keep `LLM_AUTHORIZED_CORPORA` empty in that file and terminal. Open a separate terminal for React.

```powershell
docker --context desktop-linux start irtm_postgres irtm_qdrant
Remove-Item Env:\POSTGRES_HOST, Env:\POSTGRES_PORT, Env:\POSTGRES_DB, Env:\POSTGRES_USER, Env:\POSTGRES_PASSWORD, Env:\QDRANT_URL, Env:\QDRANT_COLLECTION, Env:\BGE_M3_MODEL_DIR, Env:\CORS_ORIGINS -ErrorAction SilentlyContinue
$env:LLM_AUTHORIZED_CORPORA = ''
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --env-file backend/.env --host 127.0.0.1 --port 8000 --workers 1
```

```powershell
Set-Location frontend
$env:HOST = '127.0.0.1'
$env:PORT = '3000'
$env:REACT_APP_API_URL = 'http://127.0.0.1:8000'
npm.cmd start
```

## Start the isolated fictional demo

Use a separate PowerShell terminal at the release root. Use the verified checkpoint path from the private backend environment file. The Compose project has its own volumes and loopback ports. Keep the ignored password file for subsequent starts. The demo only authorizes exact fixture passages and exact questions from the fictional smoke-test cases. Leave `LLM_FREE_PLAN_CONFIRMED` at `0` for retrieval-only testing. Set it to `1` only when the private `backend/.env` key is on Groq Free with paid billing disabled.

```powershell
New-Item -ItemType Directory -Force .cache | Out-Null
if (-not (Test-Path -LiteralPath '.cache/phase5-demo.password')) {
    [IO.File]::WriteAllText((Join-Path $PWD '.cache/phase5-demo.password'), [guid]::NewGuid().ToString('N'))
}
$env:POSTGRES_PASSWORD = (Get-Content -Raw -LiteralPath '.cache/phase5-demo.password').Trim()
$env:POSTGRES_USER = 'synthetic_phase5_demo'
$env:POSTGRES_DB = 'postgres'
$env:POSTGRES_PORT = '55469'
$env:QDRANT_HTTP_PORT = '16369'
$env:QDRANT_GRPC_PORT = '16370'
$env:CORS_ORIGINS = 'http://127.0.0.1:3001,http://localhost:3001'
$env:BGE_M3_MODEL_DIR = '<absolute verified model path>'
$env:LLM_FREE_PLAN_CONFIRMED = '0'
docker --context desktop-linux compose -p retrieval-phase5-demo -f dev/docker-compose.yml up -d --pull never
if ($LASTEXITCODE -ne 0) { throw "Could not start fictional stores" }
.\.venv\Scripts\python.exe -B -m scripts.python.serve_fictional_demo
```

```powershell
Set-Location frontend
$env:HOST = '127.0.0.1'
$env:PORT = '3001'
$env:REACT_APP_API_URL = 'http://127.0.0.1:8001'
npm.cmd start
```

Open `http://127.0.0.1:3001`. Choose **Hybrid RRF** and **Grounded answer**. The demo automatically searches its three fictional notes and hides scripture browsing. Try `Which platform does the blue shuttle depart from?` An enabled provider should cite fictional transit note 1 and show platform 7, timings and token usage. Try `How much is a ticket?` for abstention. See the fixture script for the Arabic and Urdu questions. The API on port 8001 is local only.
