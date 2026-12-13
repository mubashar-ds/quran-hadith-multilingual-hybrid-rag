# Local development

## Source-only verification

Use Python 3.11 and Node.js 22. Create an isolated Python environment, install the CPU Torch wheel, then install the pinned dependency set. No corpus or database is required for the default unit tests. The tests generate synthetic, non-scriptural records and use in-memory Qdrant and test doubles as appropriate.

```powershell
py -3.11 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install --index-url https://download.pytorch.org/whl/cpu "torch==2.10.0+cpu"
& $python -m pip install -r dev/requirements-windows-py311.lock.txt
& $python -m pip check
& $python -m pytest -q tests
Push-Location frontend
npm ci --no-audit --no-fund
npm test -- --watch=false --runInBand
$env:CI = "true"
npm run build
Pop-Location
```

For a lightweight test-only setup, install `requirements-ci.txt` in a clean Python 3.11 environment, run `python -m pip check`, `python -m pytest -q tests`, and `python -m scripts.python.synthetic_gptoss_e2e --dry-run`. This is the backend path used by CI. The full development environment above is needed for local model inference. The workflow also runs npm from the frontend lockfile, builds with `CI=true`, and renders Compose without starting services.

## Provision authorized data outside the source tree

Review [data provenance](../docs/DATA_PROVENANCE.md) first. Use absolute paths outside this repository or the ignored `local-data/` directory. The ingestion workflow expects the research shape and exact count of each accepted corpus. A different licensed corpus edition needs separate validation before using these manifests and IDs.

| Setting | Input |
| --- | --- |
| `QURAN_CANONICAL_PATH` | Canonical merged Quran JSON with 6,236 verse IDs and trilingual fields |
| `QURAN_EMBEDDINGS_PATH` | Aligned Quran Qdrant JSONL export |
| `BUKHARI_DATA_DIR` | Directory containing the canonical and normalized exports and source snapshot under `H_Canonical` and `H_Preprocessed`. See the `FILES` constant in `scripts/python/bukhari_embeddings.py`. |
| `BUKHARI_WORK_DIR` | Private audit and embedding output folder. Default `.cache/bukhari`. |
| `BGE_M3_MODEL_DIR` | Verified local BAAI/bge-m3 snapshot at `5617a9f61b028005a4858fdac845db406aefb181`. The tokenizer is XLMRobertaTokenizerFast. Startup validates all eight pinned checkpoint files before loading. |

Review the original preprocessing and embedding workflow in [notebooks](../notebooks). Set `NOTEBOOK_DATA_DIR` to a private external directory before using the five original notebooks. The Colab notebook uses an explicit package checksum and private checkpoint folder. Cloud transfer requires separate authorization. The historical Arabic-only dense and multilingual learned sparse strategy stays unchanged.

Provide a private `backend/.env` based on `backend/.env.example`. Choose a fresh database password. Compose uses separate local ports, loopback-only bindings and named volumes. Use a new project name so no original research volumes are reused. See [persistent local configuration](../docs/LOCAL_CONFIGURATION.md) for the owner-side file layout, volume-preserving commands and `/dataset` check.

```powershell
docker compose -p retrieval-dev --env-file backend/.env -f dev/docker-compose.yml up -d
& $python -m scripts.python.quran_postgresql_ingestion
& $python -m scripts.python.quran_qdrant_ingestion
& $python -m scripts.python.bukhari_ingestion --input <validated-batch-dir>
& $python -m uvicorn backend.main:app --env-file backend/.env --host 127.0.0.1 --port 8000 --workers 1
```

Before extracting a returned GPU archive, verify its ZIP checksum and verify each member against its manifest. Accept only the expected numbered batch files, `manifest.json`, `gpu-run.json`, and `checksums.json`. Reject links, duplicate paths and unexpected entries. Use an ignored folder. The importer revalidates the sources, batch IDs and vector formats. With an authorized source snapshot, first run `python -m scripts.python.bukhari_embeddings audit --model <snapshot-dir>` and then `python -m scripts.python.prepare_bukhari_colab` to produce a new private input file.

Set `HOST=127.0.0.1` in your shell and run `npm start` from `frontend/` with `REACT_APP_API_URL` configured if necessary. Use `POST /search` with `text`, `corpus` (`quran`, `hadith`, `both`), `mode` (`semantic`, `lexical`, `hybrid`) and optional bounded `top_k`. React uses read-only `GET /library/{corpus}` and paginated `GET /library/{corpus}/{section_id}`. `GET /dataset` returns aggregate indexed and canonical counts for the active-dataset banner. Missing model, database or corpus components produce a failure state. Job and database setup are local only.

## Historical benchmarks

The original local study indexed 13,199 passages. GPU generation averaged 10.72 narrations/s on a Tesla T4, with 0.99999764 dense and 0.99998487 sparse minimum cosine agreement against six CPU FP32 examples. The 649.51 s loop excludes model loading, compatibility checks and packaging. Historical one-worker CPU FP32 HTTP tests used four Torch threads and 30 samples per corpus/mode across three languages. Warm p50/p95 in milliseconds were Quran 314/355 semantic, 404/436 sparse and 407/455 hybrid. Bukhari measured 366/482, 484/626 and 484/621. Combined measured 406/523, 570/694 and 519/604. These are engineering measurements on the historical corpus. No formal relevance evaluation was run.

For the current release checks, synthetic evaluation and deployment limits, see the [evaluation report](../docs/EVALUATION.md) and [production runbook](../docs/ORACLE_DEPLOYMENT.md).
