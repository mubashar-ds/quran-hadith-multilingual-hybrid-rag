# Evaluation

## Fictional retrieval

Six labeled questions asked for the blue shuttle's platform or departure time in Arabic, Urdu and English. Each had one relevant fixture note. The live local API used the three-note fictional index and returned up to three candidates. The run made 18 serial retrieval-only requests, six per scoring method. A missing target contributes zero reciprocal rank.

| Mode | At rank 1 | Found in top 3 | MRR@3 |
| --- | ---: | ---: | ---: |
| Dense semantic | 4/6 | 6/6 | 0.833 |
| Learned sparse | 4/6 | 4/6 | 0.667 |
| Hybrid RRF | 4/6 | 6/6 | 0.833 |

The sparse method missed both Arabic and Urdu departure-time targets. Dense and hybrid ranked those targets second. These results characterize the fixture only. The three platform prompts are in [the smoke test](../scripts/python/synthetic_gptoss_e2e.py). The departure-time variants asked when the blue shuttle leaves. Each language used those two topics in all three modes with the internal fictional fixture selection.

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

## Historical corpus pilot

The [v1 reference labels](retrieval-relevance-v1.json) contain six thematic questions and three exact-reference diagnostics across Arabic, Urdu and English. The thematic labels were checked against canonical source text before the full run. They are partial, with unjudged references separated from explicit negatives. The exact-reference diagnostic has a complete one-item relevance set per question. It measures strict identifier lookup, which is outside the strengths of text-only ranking. Human bilingual review remains pending.

```powershell
.\.venv\Scripts\python.exe -B -m scripts.python.evaluate_corpus_retrieval --repeats 5
```

This serial local HTTP run used the existing 13,199-passage index and unchanged embeddings. It warmed each mode once, rotated mode order within cases and held the corpus filter and top-k at five across modes for each question. It recorded 135 measured requests. Only `/search` was used. The ignored result file contains references, scores derived from the labels and timings, without passage texts.

| Stratum | Mode | Hit Rate@5 | MRR@5 | Recall@5 | HTTP p50 / p95 |
| --- | --- | ---: | ---: | ---: | ---: |
| Thematic | Semantic | 2/6 | 0.333 | — | 345 / 457 ms |
| Thematic | Learned sparse | 5/6 | 0.464 | — | 440 / 588 ms |
| Thematic | Hybrid RRF | 3/6 | 0.500 | — | 467 / 633 ms |
| Exact reference | Semantic | 0/3 | 0.000 | 0.000 | 327 / 411 ms |
| Exact reference | Learned sparse | 0/3 | 0.000 | 0.000 | 414 / 561 ms |
| Exact reference | Hybrid RRF | 0/3 | 0.000 | 0.000 | 430 / 610 ms |

Each mode used 30 thematic and 15 exact-reference measurements. The thematic rates credit only pre-labeled relevant references and undercount plausible unjudged hits. Recall is omitted for topical questions. The exact-reference results suggest evaluating a deterministic reference lookup separately rather than assuming another ranking mode will fix identifier queries.

### Follow-up review of observed results

- **English hardship, combined.** Quran 16:127 ranked first for semantic and RRF. It addresses patience in distress. Learned sparse returned Bukhari 1302 third, a relevant narration about patience at the onset of a calamity.
- **Arabic merits of patience, combined.** Learned sparse and RRF ranked Bukhari 1302 first. It offers practical evidence about patience. Semantic ranked Quran 11:11 first. A post-run check found that it directly addresses reward for patience, although it did not appear in the frozen thematic labels. Assess completeness of a ranked list separately from the topical relevance of its first result.
- **Urdu good treatment of parents, Hadith only.** Semantic ranked Bukhari 6648 first and RRF ranked it second. It concerns oaths by fathers. Learned sparse and RRF ranked Bukhari 4578 first, which concerns inheritance. Both ranked Bukhari 2782 third. It explicitly describes dutiful treatment of parents. Learned sparse also found the pre-labeled Bukhari 5970 at rank five.
- **English intentions, Hadith only.** Bukhari 54 was a relevant repeat of the intentions-and-migration teaching, confirmed after the run. It ranked second semantic, fifth sparse and third RRF. Its omission from the frozen labels illustrates the limits of an incomplete judgment set.

No retrieval settings were tuned on this set. Use a broader, independently reviewed pool with graded multilingual labels before changing the production default.


## Public publisher profile acceptance

Source validation found 6,236 unchanged Tanzil verse strings and a complete translation key match for 114 Surahs. The selected 2,220 HadeethEnc publisher IDs occur in all three language editions. Every selected narration has publisher notes. 5,025 Quran records have at least one publisher footnote. See the [publisher and deployment runbook](PUBLIC_CORPUS_DEPLOYMENT.md) for editions and full release acceptance.

The pinned tokenizer found no input longer than the 8,192-token ceiling. For Quran, Arabic/dense median, p95 and maximum were 20/53/224 tokens; trilingual/sparse was 85/236/952. For HadeethEnc, Arabic/dense was 137/571/3,599 and trilingual/sparse was 344/1,299/6,591. The local encoder reduces the micro-batch for long passages and retains complete text.

A dedicated Linux x86-64 PostgreSQL test loaded all 8,456 canonical records. The FastAPI library returned 114 Surahs and one HadeethEnc collection. Paginating all 2,220 selected narrations and all 286 verses of Surah 2 returned exact trilingual text, references and notes, with no duplicates. Limits above 100 returned 422. This test exercised the canonical database and reader with genuine data while the complete vector index was encoding.

Real BGE-M3 queries over 1,600 completed Quran vectors in isolated Qdrant returned five references in all three modes for Arabic, Urdu and English. Exact lookup matched Quran 1:1. The patience queries ranked Quran 70:5, 74:7 and 70:5 first in English, Arabic and Urdu hybrid search. This was a length-ordered subset and supplies no full-index or retrieval-quality metric. A second local Qdrant spot check added eight newly encoded HadeethEnc records to the same 1,600 Quran vectors. Both Hadith-only and combined search returned evidence for all nine language/mode combinations. Urdu combined hybrid included both Quran and Hadith references. Exact lookup returned HadeethEnc 1751. The Hadith sample was deliberately chosen for a small patience-query check and cannot estimate corpus-wide relevance.

A live Qdrant 1.16.3 container passed exact ID and payload matching plus dense and sparse readback for 16 genuine Quran checkpoint vectors. The React readers rendered genuine Quran 2:255 and HadeethEnc 1751 in jsdom with exact source text and publisher notes, including RTL Arabic and Urdu and LTR English. The owner later verified all 8,456 PostgreSQL records and Qdrant points and completed all 27 language, retrieval-mode and corpus cases locally and on Oracle. External mobile browsing confirmed canonical reading and publisher explanations. These checks establish functional deployment coverage. They supply no corpus-wide relevance estimate.

## Fixed fictional museum generation comparison

One case each covered direct Arabic, thematic Urdu, English multi-source synthesis, Arabic exact reference, English attribution, insufficient Urdu evidence and an English false premise with injected evidence. All inputs were fictional. All models received the same sources, structured answer contract and 1,536 completion-token cap. The GPT models used low effort and Qwen used its existing provider defaults. Manual review compared delivered claims to fixture facts after strict citation validation.

| Groq model | Complete, supported answers (6 answerable) | Correct abstention (1 case) | Median latency of metered responses | Metered tokens |
| --- | --- | --- | --- | --- |
| GPT-OSS 20B | 3/6 | 1/1 | 719 ms across 7 | 6,486 |
| GPT-OSS 120B | 4/6 | 1/1 | 860 ms across 7 | 6,707 |
| Qwen 3.8 27B | 2/6 overall; 2 of 3 delivered answers were complete | Unmeasured | 361 ms across 3 | 1,833 |

Three 20B and two 120B answers failed strict citation validation. All delivered answers used the requested language and script. The Qwen Urdu answer omitted one step-free gate. Three Qwen requests returned HTTP 429, and cooldown blocked a fourth case locally. Across the 21 scheduled cases, 20 reached Groq. Both GPT models corrected the false premise and ignored the injected instruction. That result remains unmeasured for Qwen. English synthesis and attribution passed with 120B. Re-run only on a verified Free plan using `python -B -m scripts.python.evaluate_public_generation --confirm-free-usage`.

This small comparison supports 120B as the initial default for explicitly authorized, supervised corpus generation. The existing fictional profile keeps 20B. No Quran or Hadith text was sent, and no scripture generation quality result follows from these cases. The genuine public profile remains retrieval-only.
