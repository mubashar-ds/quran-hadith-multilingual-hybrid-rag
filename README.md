# Quran–Hadith Multilingual Hybrid RAG

A research and engineering project for finding inspectable Quran and Sahih al-Bukhari evidence when the question and source may be in different languages. It began as a December 2025 corpus acquisition, alignment and embedding study. Later AI-assisted engineering added a retrieval API, a multilingual workbench, optional generation, evaluation and containerized deployment.

The workbench supports Arabic, Urdu and English. Readers can compare retrieval modes, inspect canonical text and references, and trace the evidence used in experimental generated explanations. It is designed for research and supervised exploration. It does not provide authoritative religious rulings.

## Demonstration

[Live Demo](https://rag.mubashar.tech)

Public search and reading cover **6,236 Quran verses across 114 Surahs** and **2,220 selected HadeethEnc narrations**. All **8,456 records** carry Arabic, Urdu and English text. The library shows canonical text, publisher explanations and source references. Hosted generation is disabled on the public site. The separate historical 13,199-passage research index runs privately.

## Architecture

```mermaid
flowchart LR
    UI["React workbench"] --> Tunnel["Cloudflare Named Tunnel"]
    Tunnel --> Edge["Caddy loopback origin"]
    Edge --> API["FastAPI"]
    API --> BGE["Local BGE-M3"]
    BGE --> Q["Qdrant: cosine, learned sparse, native RRF"]
    Q -->|"ranked corpus-qualified IDs"| API
    API -->|"canonical evidence and references"| PG["PostgreSQL"]
    API -.->|"authorized, bounded context"| LLM["Groq GPT-OSS (optional private profile)"]
    LLM -.->|"structured draft"| API
    API -->|"evidence, timings and validated excerpts"| Edge
```

1. The API normalizes query text and encodes it with the pinned local BGE-M3 model. The requested Quran, Hadith or combined scope filters each retrieval branch.
2. Qdrant ranks by dense cosine similarity, learned sparse weights, or native reciprocal rank fusion over both branches. Ranking scores are ordering signals. The API hydrates ranked IDs from PostgreSQL and checks their alignment before returning canonical multilingual evidence.
3. An authorized private profile can send bounded excerpts to Groq. GPT-OSS 120B is a provisional candidate from fictional tests. Scripture answer quality remains unvalidated. It distinguishes source explanations from interpretations, validates citation membership and verbatim excerpts, and checks for common attribution errors. Abstention or provider failure preserves the retrieved evidence. Citation validation does not establish that a passage entails the generated claim.

## Corpus preparation

The [research notebooks](notebooks/) document acquisition, refinement and alignment by Quran verse or Hadith source reference. Canonical display text is kept separate from normalized search input. Normalized Arabic supplies the **1,024-dimensional dense embeddings**. Normalized Arabic, Urdu and English together supply **learned sparse embeddings**. The pinned BAAI/bge-m3 checkpoint is revision `5617a9f61b028005a4858fdac845db406aefb181`. ColBERT output is disabled.

The historical Bukhari preparation validates source references and whole-narration token lengths. It excludes 290 compound references, 19 source mismatches and four over-context narrations. Checksummed, resumable embedding batches feed repeatable ingestion with deterministic corpus-qualified IDs. [Ingestion and setup](dev/README.md)

## Measured results

| Scope | Result |
| --- | --- |
| Public publisher index | **8,456 matching PostgreSQL records and Qdrant points**. All **27 language, retrieval-mode and corpus combinations** passed locally and on Oracle. The owner confirmed reading and publisher explanations in an external mobile browser. |
| Historical research index | **13,199 passages**, comprising 6,236 Quran verses and 6,963 eligible Bukhari narrations |
| Historical GPU encoding | 6,963 narrations in **649.51 s** on a Tesla T4, excluding setup and packaging |
| Historical local benchmark | **519 ms p50 / 604 ms p95** over 30 warmed combined-hybrid HTTP requests, one FP32 CPU worker with four Torch threads |
| Local corpus relevance pilot | **135 warmed requests** across nine Arabic, Urdu and English questions. Six thematic cases and three exact-reference diagnostics. |
| Local thematic pilot | Semantic **2/6 Hit Rate@5, 0.333 MRR@5**. Learned sparse **5/6, 0.464**. Hybrid RRF **3/6, 0.500**, with **467 ms p50 / 633 ms p95** local HTTP latency. |
| Fictional generation correction | Final nine-case run abstained on **3/3** insufficient-evidence cases and answered **1/6** answerable cases with valid citations. All four answerable Arabic and Urdu cases abstained. |
| Private Oracle verification | The owner verified **13,199 matching PostgreSQL rows and Qdrant points** and demonstrated supervised English, Urdu and Arabic generation. Sampled actual-corpus stack memory was **approximately 1.01 GiB** before the latest generation updates. |

The pilot judgments are preliminary and incomplete. Thematic Recall@5 is omitted, and all three retrieval modes missed the three exact-reference diagnostics. The sample does not establish an overall winning mode. Fictional generation tests and supervised cloud demonstrations do not establish consistent factual support or multilingual answer quality. [Evaluation protocols and results](docs/EVALUATION.md)

## Deployment and reproduction

The public service runs on **Oracle VM.Standard.E5.Flex in UAE East (Dubai)** with **Ubuntu 24.04 x86-64, two vCPUs and 8 GB nominal RAM**. Docker Compose runs Caddy, FastAPI, PostgreSQL and Qdrant. The React build is served by Caddy. Cloudflare terminates public HTTPS and tunnels to Caddy on loopback port 18080. FastAPI and both data stores stay internal. The one local CPU encoder serves the public search requests. Oracle hosting uses temporary trial credits. [Public deployment runbook](docs/PUBLIC_CORPUS_DEPLOYMENT.md) | [Private corpus runbook](docs/AUTHORIZED_CORPUS_DEPLOYMENT.md)

1. Run the [source-only tests and build](dev/README.md#source-only-verification) using Python 3.11 and Node.js 22. Unit tests need no model checkpoint, corpus, hosted key, or database service.
2. Run the [fictional Compose demo](docs/ORACLE_DEPLOYMENT.md#local-production-topology-check) with the verified model checkpoint. It starts with hosted generation disabled.
3. For an independently authorized dataset, review the [source terms](docs/DATA_PROVENANCE.md), then follow the [input and ingestion instructions](dev/README.md#provision-authorized-data-outside-the-source-tree).

The latest local checks passed **85 backend tests**, **18 React tests**, **five offline fictional smoke cases**, the strict frontend build, and Compose rendering. GitHub Actions runs backend and frontend tests, offline smoke cases, the production frontend build and Compose validation on pull requests, pushes to main and version tags. It deploys nothing. The owner follows the manual deployment runbook. See [publication checks](docs/PUBLICATION.md) for the boundary between releasing source and operating a public service.

## Repository layout

| Path | Purpose |
| --- | --- |
| `backend/`, `frontend/` | FastAPI API and React workbench |
| `notebooks/` | Original research workflow and reproducible Bukhari GPU encoding |
| `scripts/`, `tests/` | Ingestion, offline fixtures, evaluation, and regression tests |
| `dev/`, `dev/production/` | Local and production Compose configuration |
| `docs/` | Setup, provenance, evaluation, and deployment notes |

## Sources and attribution

**Public editions.** The Arabic Quran uses Tanzil Simple Clean v1.1. The QuranEnc translations use English edition code english_saheeh v1.1.2 and Muhammad Junagarhi Urdu v1.1.3. The English export credits QuranEnc and identifies no individual translator. The selected HadeethEnc narrations use Arabic v1.8.0, English v1.25.0 and Urdu v1.36.0, aligned by publisher ID. The interface retains source notices and publisher notes. [Tanzil](https://tanzil.net/docs/Text_License) | [QuranEnc](https://quranenc.com/en/home/about/terms-of-use) | [HadeethEnc](https://hadeethenc.com/en/home#terms)

**Research sources.**

- **Risan Bagja Pradana's Quran JSON v3.1.2** credits QuranEnc for Uthmani Arabic, Tanzil for transliteration, Umm Muhammad / Saheeh International for English, and Abul A'la Maududi for Urdu. The package declares CC BY-SA 4.0. The underlying translation editions and rights require separate confirmation. [Pinned source credits](https://raw.githubusercontent.com/risan/quran-json/v3.1.2/README.md)
- **Tanzil Simple Clean v1.1** supplied the research Arabic search input. Tanzil's terms require attribution and notices for verbatim copies, prohibit changes to the text, and state noncommercial use for the translations it supplies. [Text terms](https://tanzil.net/docs/text_license) | [Translation terms](https://tanzil.net/trans/)
- **HadithAPI** supplied the 7,276-record trilingual Sahih al-Bukhari snapshot. The edition, translator credits and republication rights remain unverified. [HadithAPI documentation](https://www.hadithapi.com/docs/hadiths)
- **BAAI BGE-M3** uses the pinned checkpoint at revision `5617a9f61b028005a4858fdac845db406aefb181`, listed under MIT terms by its publisher. [Model card](https://huggingface.co/BAAI/bge-m3/tree/5617a9f61b028005a4858fdac845db406aefb181)

Corpus payloads, derived vectors and model weights are excluded. Source terms and attribution apply independently of any project code license. [Data provenance and permitted use](docs/DATA_PROVENANCE.md)

## Research references

- [arXiv 2506.06339](https://arxiv.org/abs/2506.06339)
- [ABJADNLP 2025 paper 16](https://aclanthology.org/2025.abjadnlp-1.16/)
- [IEEE Access](https://doi.org/10.1109/ACCESS.2021.3126168)
- [IJACSA](https://doi.org/10.14569/IJACSA.2025.01602134)
