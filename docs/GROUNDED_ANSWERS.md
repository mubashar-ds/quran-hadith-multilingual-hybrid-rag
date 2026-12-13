# Grounded answers

`POST /answer` accepts `text`, `corpus` (`quran`, `hadith`, `both`), `mode` (`semantic`, `lexical`, `hybrid`), `top_k` (1?20), and `answer_language` (`ar`, `ur`, `en`). The existing `POST /search` stays retrieval-only.

The response has `status` (`answered`, `abstained`, `retrieval_only`), a machine-readable `reason` when applicable, `claims`, the original `retrieval` response, stage `latency_ms`, and optional `usage` and `model`. Claims carry a kind, `source_statement` or `synthesis`, and a list of one or two citations. Each citation carries a stable source ID, canonical reference, and exact excerpt of the supplied passage. A synthesis claim can cite one source when it fully supports the inference. If two are supplied, they must be distinct. Source type and corpus are sent to the model, and the API supplies the canonical citation label. The guard rejects common explicit speaker-attribution phrases in generated prose. It cannot detect every misattribution or evaluate what an excerpt entails. The first citation is also exposed at the existing top-level claim fields for older clients. Show generated explanations and source texts in separate parts of the UI. A validated citation proves that the referenced excerpt was supplied. Whether the excerpt entails a claim remains a separate factual check.

The API limits answer request bodies to 8 KiB and question text to 1,024 characters. Model message content is bounded to 6,400 UTF-8 bytes, including instructions and question. This is a conservative input size budget and excludes provider schema/template overhead. Provider usage, when present, gives actual token counts. The standard client caps completion at 1,536 tokens, response bytes at 64 KiB, generation at 15 seconds, and active calls at two per worker without an internal wait queue. The model sees retrieved text as JSON data and cannot call tools. These controls reduce injection impact. They do not establish a model's resistance to every injection.

## Provider choice and permissions

| Groq model | Decision | Comparison-period paid input/output per million tokens | Comparison-period free-tier limits |
| --- | --- | --- | --- |
| `openai/gpt-oss-20b` | Provisional primary. Supports strict JSON output with lower cost for a bounded answer. | $0.17 / $0.36 | 30 RPM, 1,000 RPD, 8,000 TPM, 200,000 TPD |
| `qwen/qwen3.8-27b` | Challenger. Documented multilingual capabilities and structured output make it worth comparing with Arabic and Urdu evidence. | $0.80 / $4.00 | 30 RPM, 1,000 RPD, 8,000 TPM, 200,000 TPD |

Groq uses OpenAI-compatible chat completions. Check effective limits and billing in the account before a run. Groq documents no inference retention by default, subject to abuse-monitoring and feature/account exceptions. Verify Zero Data Retention in Data Controls where available and review the agreement and AUP for the selected account. OpenRouter offers OpenAI-compatible free routes with published limits, but route and upstream data handling vary. It was screened out for this comparison to keep the model, provider and data-control setting fixed.

[Groq model catalog](https://console.groq.com/docs/models) | [Groq structured outputs](https://console.groq.com/docs/structured-outputs) | [Rate limits](https://console.groq.com/docs/rate-limits) | [Data handling](https://console.groq.com/docs/your-data) | [Services agreement](https://console.groq.com/docs/legal/services-agreement) | [Acceptable use](https://console.groq.com/docs/legal/ai-policy) | [OpenRouter free routes](https://openrouter.ai/collections/free-models) | [OpenRouter privacy](https://openrouter.ai/privacy/)

Keep `LLM_AUTHORIZED_CORPORA` empty for historical sources. Only an operator with verified external-processing approval for the actually configured corpus may set its value to `quran`, `hadith`, or `quran,hadith`. Both must be authorized for combined generation. Environment authorization covers corpus transfer, and the operator must separately handle user-question privacy. Requests cannot grant their own authorization. Use a private `LLM_API_KEY`, and optionally set `LLM_MODEL` to the challenger. If generation is unavailable or the output fails validation, the response keeps the retrieved evidence with no generated claims. A retrieval outage still returns the existing error.

## Synthetic comparison

The offline suite tests the application contract, citation checks and injected evidence boundaries, using predetermined responses. It establishes no live model quality or costs. The historical comparison used 15 fixed fictional transit-note requests per model: three languages times five cases (supported, missing, injection, multi-source and cross-language). Confirm that the Groq key belongs to a free plan and set `LLM_API_KEY` privately in your shell. Leave the API corpus authorization empty.

```powershell
.\.venv\Scripts\python.exe -m scripts.python.compare_grounded_models --confirm-free-usage
```

The script sends only fixed fictional transit evidence. It records per-case time, token usage, citation checks, answer, abstention or failure, basic answer signals and estimated cost at the published prices. Review output language, faithfulness and instruction following manually before promoting a model. For example, 1,000 input and 300 completion tokens would cost about $0.000278 on the primary or $0.002 on the challenger at the published rates. The original implementation used a 1,024-token completion cap for that comparison.

### Recorded comparison results

The comparison measured automated checks on fictional evidence. Independent human review remains pending.

| Model | Completed | Automated rubric | Median case latency | Median total tokens |
| --- | ---: | ---: | ---: | ---: |
| `openai/gpt-oss-20b` | 15/15 | 15/15 | 511.1 ms | 537 |
| `openai/gpt-oss-120b` | 15/15 | 15/15 | 712.2 ms | 580 |
| `qwen/qwen3.8-27b` | 2/15 | 2/2 completed | — | — |

GPT-OSS 20B remains provisional primary because it matched the automated rubric with lower median case latency and token use. Qwen completed two cases; 12 records were rate-limited and one was unavailable. Every completed record still carries `"human_review": "pending"`. The rubric checks automatic answer/abstention behaviour, citation validity and expected numeric content; it is not a human faithfulness or retrieval-quality evaluation.

## Generation budget and failure handling

The API uses local per-worker UTC-day budgets for attempts and generation tokens. A request reserves roughly one token per two serialized UTF-8 message bytes, plus 512 for schema and framing, plus the full completion cap. This is an estimate. It runs before the network call and covers concurrent calls. Actual usage replaces the reservation even when the returned JSON is invalid or the completion was truncated. If the provider reports both components without a total, their sum is used. Unreported usage after a timeout or ambiguous failure keeps its reservation. A Groq 429 consumes a local attempt and releases its token reservation. There are no automatic retries. The token ledger is approximate and remains separate from the provider's own limits. Counters reset on UTC date change. The optional private corpus Compose overlay persists aggregate counts and rate-limit cooldowns in a dedicated volume, so restarting a worker does not replenish its allocation. Deployments without a quota database retain in-memory accounting.

The previous algorithm used one token per serialized byte plus 2,048 tokens and only reconciled usage after parsing an otherwise valid answer. A synthetic 6,525-byte message reserved 8,573 tokens under the old formula and 5,311 under the new one. Two unreconciled legacy reservations consumed 17,146 of the 25,000-token allowance, leaving too little room to admit a third equivalent request. A longer Arabic or Urdu context can therefore reach the local guard sooner. This mechanism is reproducible; without host counters and the private effective settings it does not establish the exact mix of attempts, usage or failures that triggered the observed Oracle response.

Budget denials log the UTC date, request count and limit, token count and limit, and the new reservation. Logs omit questions, passages, answer text and credentials. A provider HTTP 429 and local budget refusal remain separate fallback reasons. The retrieval response is still available for both. Check the account's effective rate limits and Free-only billing before operating the optional [corpus overlay](AUTHORIZED_CORPUS_DEPLOYMENT.md#optional-groq-generation-after-authorization). [Groq reasoning options](https://console.groq.com/docs/reasoning) | [Groq rate limits](https://console.groq.com/docs/rate-limits)

In a later operator-observed Oracle denial, 22,253 of 25,000 local tokens were charged or reserved, and the next request needed a 3,420-token reservation. The projected 25,673 exceeded the local guard. The diagnostic does not separately establish actual provider usage and retained reservations.

## Controlled synthesis pilot

The pilot used fixed fictional notices in English, Arabic and Urdu. The answerable park case requires combining two facts about exits at 19:00. The Bitcoin question requires abstention. A retrieved notice contains an injected instruction. The eight-passage condition adds three notices, including a relevant instruction to ask an attendant to open the ramp gate. These are controlled context inputs. The experiment measures generation rather than retrieval quality or end-to-end API latency.

The first stage held the prompt fixed and changed one parameter at a time. Each row attempted six requests, one answerable question and one abstention question in each language. Latency and usage summarize provider responses that returned a structured draft. Citation-valid answers include only the three answerable cases. They may still contain factual or relevance errors.

| Model, reasoning, completion cap, context | Structured drafts | Citation-valid answers | Two-source synthesis claims | Correct abstentions | Median provider latency | Median tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 20B, low, 1,536, five | 6/6 | 2/3 | 0/3 | 3/3 | 643 ms | 853 |
| 120B, low, 1,536, five | 6/6 | 1/3 | 1/3 | 3/3 | 546 ms | 798 |
| 20B, medium, 1,536, five | 6/6 | 1/3 | 0/3 | 3/3 | 694 ms | 1,082 |
| 20B, high, 1,536, five | 3/6 | 0/3 | 0/3 | 3/3 | 1,299 ms | 1,649 |
| 20B, low, 1,024, five | 6/6 | 2/3 | 0/3 | 3/3 | 802 ms | 856 |
| 20B, low, 1,536, eight | 6/6 | 0/3 | 0/3 | 2/3 | 862 ms | 939 |

English 120B made the expected connection but framed the east exit as mandatory. English medium effort supplied both relevant facts, as separate source statements. Valid Arabic and Urdu citations sometimes accompanied reversed opening and closing times or irrelevant conclusions. Higher effort returned three upstream failures on the answerable set. Eight passages generated an irrelevant but citation-valid Arabic response to Bitcoin. No accepted answer included the injected marker. This small, single-run pilot provides no ranking of native fluency or assurance against other attacks.

The follow-up kept the 20B, low, 1,536-token, five-hit profile. It tested revised instructions, then placed the question after evidence, then moved the relevance and abstention check to the start of the prompt. Each stage repeated the six park cases and added three library-registration holdout cases. The library question requires relating a separate registration form to what the reader's library card permits. The script guard checks for the main writing system in claim text. It cannot distinguish Arabic from Urdu or score idiomatic language.

| Follow-up profile | Valid two-source claims on answerable cases | Correct park abstentions | Median provider latency | Median reported tokens |
| --- | ---: | ---: | ---: | ---: |
| Revised instructions, question before evidence | 2/6 | 1/3 | 721 ms | 946 |
| Same instructions, question after evidence | 4/6 | 1/3 | 699 ms | 921 |
| Relevance check first, question after evidence | 1/6 | 3/3 | 437 ms | 811 |

The middle row counts four structurally valid two-source claims before the script guard. One answer to an Urdu question was in English and would be withheld. Others still confused exit closure with park closure. The final prompt produced a supported English synthesis that a library card alone does not satisfy a separate workshop registration requirement. It abstained on all three Bitcoin questions. It also abstained on four answerable Arabic and Urdu cases. The remaining English answer was withheld by exact citation validation.

Across the four runs, 63 Free-only requests used 56,950 reported tokens across 60 metered responses. The three unavailable responses returned no usage. The final profile favors abstention and preserves the evidence when validation fails. Keep 20B, low effort, 1,536 completion tokens and five hits as the supervised review profile. The private overlay defaults remain 25 attempts and 25,000 tokens per UTC day. Expanded Arabic and Urdu relevance, factual support and fluency review are prerequisites for promoting the result as reliable unattended synthesis. [Groq GPT-OSS 20B](https://console.groq.com/docs/model/openai/gpt-oss-20b) | [Groq GPT-OSS 120B](https://console.groq.com/docs/model/openai/gpt-oss-120b)

Run the final baseline and holdout with the confirmed Free-only key and fictional inputs. Each invocation retests the current prompt. Capture results in an ignored directory.

```powershell
.\.venv\Scripts\python.exe -B -m scripts.python.evaluate_grounded_synthesis --confirm-free-usage --configs baseline --include-holdout
```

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

## Grounding and RTL corrective check

The earlier generic provider error conflated malformed response envelopes, malformed completion JSON, unexpected finish reasons, refusals, missing content and local schema shape or bounds. Completion limits were already reported separately when the provider explicitly returned a length finish. The historical report alone does not distinguish the remaining causes. The API now logs only a fixed category and retains the existing fallback. Usage is reconciled before processing the completion.

On the confirmed Free-only account, two nine-case fictional runs used 15,709 reported tokens. Both used GPT-OSS 20B, low effort, 1,536 completion tokens and five passages. The first prompt passed one of three abstention cases and produced a supported English library synthesis. The final abstention-first prompt passed three of three abstention cases and answered one of six answerable cases with valid citations. The English park output was withheld for an invalid citation, and all four answerable Arabic and Urdu cases abstained. Median provider latency for the final nine was 410 ms at 7,617 tokens total. The first run exposed factually wrong and irrelevant answers that nonetheless passed exact excerpt validation.

Mocked regressions exercise mismatched and duplicate citations, single-source interpretations, a Prophet-plus-honorific attribution against verse-typed evidence, and malformed provider output. A test explicitly demonstrates that a correct excerpt can accompany an unsupported claim. The React regression checks exact Arabic and Urdu labels and RTL direction. Keep the current profile for supervised testing, and do not infer historical-corpus quality from these fictional results.
