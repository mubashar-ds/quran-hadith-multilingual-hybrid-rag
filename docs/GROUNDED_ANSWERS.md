# Grounded answers

`POST /answer` accepts `text`, `corpus` (`quran`, `hadith`, `both`), `mode` (`semantic`, `lexical`, `hybrid`), `top_k` (1?20), and `answer_language` (`ar`, `ur`, `en`). The existing `POST /search` stays retrieval-only.

The response has `status` (`answered`, `abstained`, `retrieval_only`), a machine-readable `reason` when applicable, `claims`, the original `retrieval` response, stage `latency_ms`, and optional `usage` and `model`. Claims contain the generated explanation, stable source ID, canonical reference, and an exact excerpt from the supplied evidence. Show generated explanations and source texts in separate parts of the UI. A validated citation proves that the referenced excerpt was supplied. Whether the excerpt entails a claim remains a separate factual check.

The API limits answer request bodies to 8 KiB and question text to 1,024 characters. Model message content is bounded to 6,400 UTF-8 bytes, including instructions and question. This is a conservative input size budget and excludes provider schema/template overhead. Provider usage, when present, gives actual token counts. The client caps completion at 1,024 tokens, response bytes at 64 KiB, generation at 15 seconds, and active calls at two per worker without an internal wait queue. The model sees retrieved text as JSON data and cannot call tools. These controls reduce injection impact. They do not establish a model's resistance to every injection.

## Provider choice and permissions

| Groq model | Decision | Comparison-period paid input/output per million tokens | Comparison-period free-tier limits |
| --- | --- | --- | --- |
| `openai/gpt-oss-20b` | Provisional primary. Supports strict JSON output with lower cost for a bounded answer. | $0.17 / $0.36 | 30 RPM, 1,000 RPD, 8,000 TPM, 200,000 TPD |
| `qwen/qwen3.8-27b` | Challenger. Documented multilingual capabilities and structured output make it worth comparing with Arabic and Urdu evidence. | $0.80 / $4.00 | 30 RPM, 1,000 RPD, 8,000 TPM, 200,000 TPD |

Groq uses OpenAI-compatible chat completions. Check effective limits and billing in the account before a run. Groq documents no inference retention by default, subject to abuse-monitoring and feature/account exceptions. Verify Zero Data Retention in Data Controls where available and review the agreement and AUP for the selected account. OpenRouter offers OpenAI-compatible free routes with published limits, but route and upstream data handling vary. It was screened out for this comparison to keep the model, provider and data-control setting fixed.

[Groq model catalog](https://console.groq.com/docs/models) ? [Groq structured outputs](https://console.groq.com/docs/structured-outputs) ? [Rate limits](https://console.groq.com/docs/rate-limits) ? [Data handling](https://console.groq.com/docs/your-data) ? [Services agreement](https://console.groq.com/docs/legal/services-agreement) ? [Acceptable use](https://console.groq.com/docs/legal/ai-policy) ? [OpenRouter free routes](https://openrouter.ai/collections/free-models) ? [OpenRouter privacy](https://openrouter.ai/privacy/)

Keep `LLM_AUTHORIZED_CORPORA` empty for historical sources. Only an operator with verified external-processing approval for the actually configured corpus may set its value to `quran`, `hadith`, or `quran,hadith`. Both must be authorized for combined generation. Environment authorization covers corpus transfer, and the operator must separately handle user-question privacy. Requests cannot grant their own authorization. Use a private `LLM_API_KEY`, and optionally set `LLM_MODEL` to the challenger. If generation is unavailable or the output fails validation, the response keeps the retrieved evidence with no generated claims. A retrieval outage still returns the existing error.

## Synthetic comparison

The offline suite tests the application contract, citation checks and injected evidence boundaries, using predetermined responses. It establishes no live model quality or costs. The comparison script sends 15 fixed fictional transit-note requests per model: three languages times five cases (supported, missing, injection, multi-source and cross-language). Confirm that the Groq key belongs to a free plan and set `LLM_API_KEY` privately in your shell. Leave the API corpus authorization empty.

```powershell
.\.venv\Scripts\python.exe -m scripts.python.compare_grounded_models --confirm-free-usage
```

The script sends only fixed fictional transit evidence. It records per-case time, token usage, citation checks, answer, abstention or failure, basic answer signals and estimated cost at the published prices. Review output language, faithfulness and instruction following manually before promoting a model. For example, 1,000 input and 300 completion tokens would cost about $0.000278 on the primary or $0.002 on the challenger at the published rates. The implementation itself made no live requests or charges.

### Recorded comparison results

The comparison measured automated checks on fictional evidence. Independent human review remains pending.

| Model | Completed | Automated rubric | Median case latency | Median total tokens |
| --- | ---: | ---: | ---: | ---: |
| `openai/gpt-oss-20b` | 15/15 | 15/15 | 511.1 ms | 537 |
| `openai/gpt-oss-120b` | 15/15 | 15/15 | 712.2 ms | 580 |
| `qwen/qwen3.8-27b` | 2/15 | 2/2 completed | — | — |

GPT-OSS 20B remains provisional primary because it matched the automated rubric with lower median case latency and token use. Qwen completed two cases; 12 records were rate-limited and one was unavailable. Every completed record still carries `"human_review": "pending"`. The rubric checks automatic answer/abstention behaviour, citation validity and expected numeric content; it is not a human faithfulness or retrieval-quality evaluation.

## Isolated synthetic end-to-end smoke test

`scripts/python/synthetic_gptoss_e2e.py` is a five-case smoke test, not a model comparison. It runs the real `/answer` route with an in-memory Qdrant collection, fixed fictional transit notes and a deterministic encoder. It never loads PostgreSQL, the external model, an original corpus or `.env`. The cases cover English, Arabic and Urdu answers, a missing-answer abstention, and an injected instruction. Every generated claim still passes the normal locale citation check.

Exercise the harness without a key or network first:

```powershell
.\.venv\Scripts\python.exe -m scripts.python.synthetic_gptoss_e2e --dry-run
```

The dry-run uses a deterministic in-process provider and is not a Groq quality result. For the owner-run live smoke test, use a private free-tier key and leave historical corpus authorization empty:

```powershell
# PowerShell 7: the key is not echoed.
$env:LLM_FREE_PLAN_CONFIRMED = '1'
$env:LLM_MODEL = 'openai/gpt-oss-20b'
$env:LLM_API_KEY = Read-Host -MaskInput 'Groq API key (free plan)'
.\.venv\Scripts\python.exe -m scripts.python.synthetic_gptoss_e2e --confirm-free-usage |
  Tee-Object -FilePath .cache/phase5-synthetic-gptoss20b.jsonl
Remove-Item Env:\LLM_API_KEY, Env:\LLM_MODEL, Env:\LLM_FREE_PLAN_CONFIRMED
```

On Windows PowerShell 5.1, replace the key prompt with:

```powershell
$secure = Read-Host -AsSecureString 'Groq API key (free plan)'
$env:LLM_API_KEY = [System.Net.NetworkCredential]::new('', $secure).Password
```

Only fixed fictional transit notes are sent. The script reports per-case status, citation completeness, the no-override check, latency and provider usage, then exits nonzero if any check fails. This is a smoke test for wiring and safety behavior, not human faithfulness, retrieval relevance or production latency evidence.

## Frontend integration

The React workbench calls `/search` for retrieval-only mode and `/answer` for grounded mode. It separates generated claims, exact cited excerpts and canonical evidence, and keeps evidence visible for abstention and every retrieval-only fallback. Answer text and source fields carry explicit `lang` and `dir` attributes. The answer language selector is disabled outside grounded mode. Technical details expose retrieval stages, generation time, total time, model and provider token counts when supplied. Ranking values are labelled by retrieval method (`RRF`, `Cosine` or `Sparse`) and described as ordering signals rather than confidence probabilities. The banner reports the live active-dataset counts from `/dataset` and whether hosted generation is configured and authorized.
