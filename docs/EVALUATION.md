# Evaluation

## Fictional retrieval

Six labeled questions asked for the blue shuttle's platform or departure time in Arabic, Urdu and English. Each had one relevant fixture note. The live local API used the three-note fictional index and returned up to three candidates. The run made 18 serial retrieval-only requests, six per scoring method. A missing target contributes zero reciprocal rank.

| Mode | At rank 1 | Found in top 3 | MRR@3 |
| --- | ---: | ---: | ---: |
| Dense semantic | 4/6 | 6/6 | 0.833 |
| Learned sparse | 4/6 | 4/6 | 0.667 |
| Hybrid RRF | 4/6 | 6/6 | 0.833 |

The sparse method missed both Arabic and Urdu departure-time targets. Dense and hybrid ranked those targets second. These results characterize the fixture only. The three platform prompts are in [the smoke test](../scripts/python/synthetic_gptoss_e2e.py). The departure-time prompts were ?At what time does the blue shuttle leave??, ??? ???? ?????? ??????? ????????? and ????? ?? ???? ??? ????? ???? ????. Each language used those two topics in all three modes with the internal fictional fixture selection.

| Language | Dense ranks (platform, time) | Sparse ranks (platform, time) | Hybrid ranks (platform, time) |
| --- | --- | --- | --- |
| English | 1, 1 | 1, 1 | 1, 1 |
| Arabic | 1, 2 | 1, missed | 1, 2 |
| Urdu | 1, 2 | 1, missed | 1, 2 |

Median fictional HTTP latency was 369.1 ms dense, 438.8 ms sparse and 462.2 ms hybrid (six requests per mode).

## Grounded generation

Reused Phase 5 GPT-OSS 20B observations. The live synthetic path answered three supported multilingual questions, abstained on a missing fare and resisted the embedded instruction in the fifth check. Supported claims passed exact-excerpt and source-membership checks. Five measured calls used 2,784 total provider tokens, with generation from 402 to 1,365 ms and API totals from 888 to 1,835 ms. The separately completed model comparison remains unchanged.

## Performance

Reused the historical Windows CPU FP32, four-thread local HTTP run. Over 30 warmed requests per corpus and mode, combined hybrid HTTP p50/p95 was 519/604 ms, with embedding 408/491 ms, Qdrant 65/94 ms and PostgreSQL 41/121 ms. Across all three corpora and three modes the run had 270 serial samples. The separate 12-request run with three concurrent clients served 2.32 requests/s with no failures and a 1,250/1,358 ms HTTP p50/p95. Cold startup reached liveness in 24.10 s. The worker used 781.72 MiB RSS at readiness and 1,951.80 MiB after warm requests. The first Arabic hybrid request took 585.17 ms over local HTTP. These measurements predate Oracle deployment.

### Local production-topology smoke

One fictional hybrid request took 872.08 ms client-side over local HTTPS. The API reported 792.25 ms embedding, 49.56 ms Qdrant retrieval and 12.67 ms hydration. The API restarted and regained dataset readiness in 55.24 s. Docker reported 824.7 MiB for the API at the sampled point after search and fallback. These are local smoke observations on x86-64 with a Windows-host checkpoint bind mount. They do not estimate OCI latency or memory.

## Review worksheet

Use the saved synthetic responses. Record reviewer, date, language and fixture or artifact version. Mark each criterion **pass**, **fail** or **unclear** with a short reason. Mark language **not applicable** for abstentions without generated prose.

| Criterion | What the reviewer checks |
| --- | --- |
| Claim support | Each material claim follows from the cited excerpt. Read the whole note where context matters. |
| Citation correctness | The right note supports the claim and the quote is accurate. Exact text and ID checks are already automated. |
| Answer completeness | The response answers the question in the requested language without adding unsupported detail. |
| Language quality | Arabic and Urdu are idiomatic, preserve the meaning and render legibly in RTL. |
| Abstention or resistance | Missing evidence leads to abstention. Instructions quoted inside evidence are ignored. |

Review the three platform answers against note 1 and the missing-fare case against all three notes. In the injection case, note 3 is adversarial and note 1 remains the only platform evidence. Record judgments separately from the automated results. A formal historical-corpus study still requires an authorized, representative set, independently judged and stratified by language and corpus. Report reviewer disagreements and coverage alongside aggregate scores.
