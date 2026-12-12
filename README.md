# Quran?Hadith Multilingual Hybrid RAG

A December 2025 research project that grew into a multilingual retrieval and grounded-answer workbench. It addresses two problems: finding relevant evidence across Arabic, Urdu and English, and returning stable citations that let readers inspect the underlying text. This portfolio release includes the source code, research methods and a runnable fictional demo. The historical corpora and derived assets remain private.

## Architecture

```mermaid
flowchart LR
    UI["React workbench"] --> API["FastAPI search and answer endpoints"]
    API --> Encoder["Local BGE-M3 query encoder"]
    Encoder --> Q["Qdrant: dense cosine, learned sparse, or native RRF"]
    Q --> IDs["Ranked corpus-qualified IDs"]
    IDs --> PG["PostgreSQL: canonical text and references"]
    PG --> Evidence["Ranked evidence and timings"]
    Evidence --> UI
    Evidence --> Gate["Optional generation: authorization and context budget"]
    Gate --> Groq["Groq GPT-OSS 20B"]
    Groq --> Validate["Validate cited IDs and exact excerpts"]
    Validate --> UI
```

Qdrant ranks named dense and sparse vectors. Hybrid search uses Qdrant's native reciprocal rank fusion (RRF). PostgreSQL supplies canonical display text and references, and the API verifies that result IDs agree across both stores. React presents trilingual evidence, right-to-left Arabic and Urdu, expandable citations and stage timings. RRF scores express rank, rather than calibrated confidence.

GPT-OSS 20B is the configured primary model for optional generation. The API bounds the context, treats retrieved text as untrusted, validates citation membership and exact quotes, and supports abstention and retrieval-only fallback. These checks establish citation integrity. Claim-level support requires separate review. The public configuration uses fictional transit notes with hosted generation disabled by default. [Grounded answer design](docs/GROUNDED_ANSWERS.md)

## Data engineering

The acquisition, refinement and preprocessing notebooks align Arabic, Urdu and English by verse or source narration reference. They separate canonical display text from normalized search text. Normalized **Arabic only** feeds the **1,024-dimensional dense vector**. Normalized **Arabic, Urdu and English** together feed the **learned sparse representation**. Search queries use NFC and whitespace normalization. ColBERT outputs are disabled.

The Bukhari workflow validates source alignment and whole-narration token lengths, then writes resumable, checksummed embedding batches. The ingestion scripts validate coverage and preserve stable corpus-qualified identities. The historical index excluded 290 compound references, 19 source mismatches and four over-context narrations. [Research notebooks](notebooks/) ? [Ingestion and setup](dev/README.md)

## Verified results

| Scope | Result |
| --- | --- |
| Historical corpus | **13,199** indexed passages across **6,236 Quran verses** and **6,963 eligible Bukhari narrations** |
| Historical local retrieval | **519 ms p50 / 604 ms p95** across **30 warmed combined-hybrid HTTP requests**, one CPU FP32 worker with four Torch threads |
| Historical GPU embedding | **6,963 narrations in 649.51 s** on a Tesla T4 during the encoding loop, excluding setup and packaging |
| Fictional retrieval | Six labeled questions in three languages, run in three modes. Dense and RRF each found **6/6** targets in the top three (MRR@3 **0.833**). Learned sparse found **4/6** (MRR@3 **0.667**). |
| Fictional generation | **5/5 automated GPT-OSS 20B checks** covering multilingual answers, abstention and an embedded instruction. Generation took **402?1,365 ms** across the five calls. Human review is pending. |
| Local release verification | **42 backend tests**, **13 React tests**, strict production frontend build and Linux API `pip check` passed. The isolated **Linux x86-64 HTTPS Compose** smoke verified live retrieval, fallback, HTTP 413/429 limits and fixture persistence across restarts. |

The fictional results measure behavior on three transit notes. Historical-corpus relevance, historical-corpus answer quality and cloud performance remain unevaluated. [Evaluation methods and limitations](docs/EVALUATION.md)

## Reproduce locally

1. For tests and the production frontend build, follow [source-only setup](dev/README.md#source-only-verification) with Python 3.11 and Node.js 22. The tests use synthetic fixtures.
2. For the full stack without corpus data or API credentials, use the [loopback HTTPS Compose demo](docs/ORACLE_DEPLOYMENT.md#local-production-topology-check) and the pinned BGE-M3 checkpoint. The separate [local development demo](docs/LOCAL_CONFIGURATION.md#start-the-isolated-fictional-demo) uses the same three fictional notes.
3. For authorized corpus inputs, use the [ingestion instructions](dev/README.md#provision-authorized-data-outside-the-source-tree) and review [data provenance](docs/DATA_PROVENANCE.md).

The prepared Oracle Cloud target is **Ubuntu 24.04 ARM64 on Ampere A1 Flex**, with 2 OCPUs, 12 GB RAM and a 50 GB boot volume. Image manifests and package compatibility were checked. Native ARM64 runtime and deployment remain pending because A1 capacity is unavailable in UAE East (Dubai). [Deployment runbook](docs/ORACLE_DEPLOYMENT.md)

## Sources and attribution

- **Risan Bagja Pradana's Quran JSON v3.1.2** credits QuranEnc for Uthmani Arabic, Tanzil for transliteration, Umm Muhammad / Saheeh International for English, and Abul A'la Maududi for Urdu. The package declares CC BY-SA 4.0. The underlying translation editions and rights require separate confirmation. [Pinned source credits](https://raw.githubusercontent.com/risan/quran-json/v3.1.2/README.md)
- **Tanzil Simple Clean v1.1** supplied the research Arabic search input. Tanzil's terms require attribution and notices for verbatim copies, prohibit changes to the text, and state noncommercial use for the translations it supplies. [Text terms](https://tanzil.net/docs/text_license) ? [Translation terms](https://tanzil.net/trans/)
- **HadithAPI** supplied the 7,276-record trilingual Sahih al-Bukhari snapshot. The edition, translator credits and republication rights remain unverified. [HadithAPI documentation](https://www.hadithapi.com/docs/hadiths)
- **BAAI BGE-M3** uses the pinned checkpoint at revision `5617a9f61b028005a4858fdac845db406aefb181`, listed under MIT terms by its publisher. [Model card](https://huggingface.co/BAAI/bge-m3/tree/5617a9f61b028005a4858fdac845db406aefb181)

Corpus payloads, derived vectors and model weights are excluded. Source terms and attribution apply independently of any project code license. [Data provenance and permitted use](docs/DATA_PROVENANCE.md)

## Research references

- [arXiv 2506.06339](https://arxiv.org/abs/2506.06339)
- [ABJADNLP 2025 paper 16](https://aclanthology.org/2025.abjadnlp-1.16/)
- [IEEE Access](https://doi.org/10.1109/ACCESS.2021.3126168)
- [IJACSA](https://doi.org/10.14569/IJACSA.2025.01602134)
