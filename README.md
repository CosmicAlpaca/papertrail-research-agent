# PaperTrail

Search arXiv and OpenAlex, then read and compare papers with page-cited AI analysis. A local int8 GTE ModernBERT reranker selects relevant papers; a hosted model explains methods, evaluation results and limitations from available PDF text. The interface offers accessible day and night themes with a white/blue and navy/blue palette.

**Live app:** https://papertrail-production-da48fd85.up.railway.app

[Watch the silent feature tour](docs/PaperTrail-Feature-Tour.mp4) · [Current research report](docs/PaperTrail-Research-Report.pdf) · [Speaking script](docs/PaperTrail-Presentation-Script.txt) · [Historical pilot report](docs/archive/PaperTrail-Pilot-2026-11-25.pdf)

## What works

- Review/edit LLM-generated queries, inclusion criteria, publication years, and access filters before searching.
- arXiv search plus OpenAlex keyword + native semantic search; DOI/title deduplication; reciprocal-rank fusion; real local neural reranking.
- A bounded LangGraph workflow with citation exploration and one criterion-driven repair round when evidence coverage is incomplete.
- Per-paper criterion ledger: supported, contradicted, or uncertain. Non-uncertain judgments require an exact source quote found independently in the supplied metadata.
- Criteria-first results, source quotation inspector, actual reference links, discovery trace, and JSON/CSV/BibTeX exports.
- Select up to four papers for saved analyses: plain-English explanations, method comparisons, datasets, results and limitations. Each finding needs a checked source quote and an actual PDF page or an abstract reference.
- A page-grounded eligibility audit compares original abstract checks with PDF evidence, preserves counter-evidence and uncertainty, and exports saved decision notes.
- An explicit **Search goal** control separates specific-paper anchoring from topical discovery. Automatic intent switching was tested and rejected after a frozen extension regression.
- Separate workspaces, private PDF storage, saved analyses, durable PostgreSQL in production and SQLite locally. Settings provide day/night mode and an optional private access-file transfer.

Analysis reads bounded excerpts from available **arXiv PDFs**, with page citations. Other papers use explicitly labelled abstracts. Source matching checks attribution, not logical entailment. Private text-based PDFs can be uploaded to the workspace (20 MB each, up to 20 stored PDFs); select up to four for analysis. Image-only scans require external OCR. No overall superiority over Google Scholar or Asta is claimed. The pilot findings and comparison limitations are documented under `docs/` and `evaluation/`.

## Models

| Component | Model | Where it runs |
|---|---|---|
| Planning, criteria assessment, grounded Q&A | `gemini-3.6-flash`, fallback `gemini-2.5-flash` | User's Gemini API account, via OpenAI-compatible endpoint |
| Neural reranking | `Alibaba-NLP/gte-reranker-modernbert-base` (ONNX int8) | Locally on CPU / application container; no inference API |
| Native semantic retrieval | OpenAlex's semantic-search service | OpenAlex; their documented Qwen3-Embedding-0.6B index |

The deployed reranker is a pretrained GTE ModernBERT model, quantized for CPU inference. It is not newly trained on this task. No fabricated training or tuning claims are made. Feedback is stored for evaluation and does not automatically retrain a model. This new build uses hosted inference with the user's authorization.

## Run locally

Requires Python 3.12 and Node.js 22. Windows PowerShell:

```powershell
Set-Location D:\PaperTrail
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env privately: set OPENALEX_API_KEY and LLM_API_KEY.
Set-Location web
npm ci
npm run build
Set-Location ..
uvicorn server.main:app --host 127.0.0.1 --port 8010
```

Open http://127.0.0.1:8010. For frontend development run `npm run dev` in `web`; Vite proxies `/api` to port 8010. The neural model downloads on first startup; `/api/status` reports readiness. Retrieval falls back explicitly to RRF if weights are still loading.

On this machine the existing working Python environment is `D:\LiteratureReviewAI\.venv\Scripts\python.exe`. Primary sources and artifacts are in `D:\PaperTrail`. Keep `.env` private. Do not put keys into frontend code, repository files, public URLs, or screenshots.

## Database and access

Local default: `sqlite:///./work/papertrail.sqlite3`. Production accepts `postgres://`, `postgresql://`, or `postgresql+psycopg://` URLs and uses psycopg 3. Tables are created on startup. Set `DATABASE_URL` to a database you control.

The browser stores a random workspace capability. The access file contains that private capability; do not share it publicly. Only its SHA-256 hash is stored server-side. Use **Settings -> Access on another device -> Save access file** and keep the file private. A lost key cannot be recovered from the database. Workspace authorization applies to reads, feedback, chat, and exports. Optional `ACCESS_CODE` limits workspace creation.

Current Railway project `6817ba60-5ba4-49d2-a073-6719f0787de1` is in **Hai Nguyen's Projects**, with separate `papertrail` and `Postgres` services. Manage it at https://railway.com/project/6817ba60-5ba4-49d2-a073-6719f0787de1 . Database access, backups, variables, billing, and service lifecycle remain under that account. The original literature-review deployment is separate.

## Deploy on Railway

The multistage Dockerfile builds React and installs ONNX Runtime for CPU inference. Model weights and tokenizer are pinned to revision `f7481e6055501a30fb19d090657df9ec1f79ab2c`. For a different ONNX model, set its compatible `RERANKER_MODEL` and `RERANKER_REVISION` explicitly. Set service variables privately:

```text
DATABASE_URL=${{Postgres.DATABASE_URL}}
OPENALEX_API_KEY=<your key>
LLM_API_KEY=<your inference key>
LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
LLM_MODEL=gemini-3.6-flash
LLM_FALLBACK_MODEL=gemini-2.5-flash
```

Then `railway up --service papertrail --detach` and generate a domain targeting port 8080. Health check: `/api/status`. Run **one application replica/worker**: the bounded job queue and rate limits are process-local. PostgreSQL persists finished runs; interrupted jobs are marked failed after restart with their plan preserved. Production scale requires a durable worker queue and shared rate limiter. No database credentials or model keys are embedded in the image.

## Verification and evaluation

```powershell
pip install pytest
python -m pytest -q
python -m evaluation.run_pilot --base http://127.0.0.1:8010
python -m evaluation.metrics
```

The pilot makes real API/inference calls. The initial eight-run pilot used MiniLM before the model upgrade; its saved results are retained unchanged. `python -m evaluation.model_replay` compares the current int8 ModernBERT model with cached candidate records without new hosted calls. This replay is a development comparison, not a held-out evaluation. Its fixed sample is defined before execution in `evaluation/litsearch-pilot-tasks.json`. The source is the official LitSearch dataset. It is a small transfer test to OpenAlex, not the official fixed-corpus benchmark. Metrics measure known-target title matches; unjudged papers are not automatically irrelevant. Stage snapshots expose single semantic retrieval, hybrid RRF, neural reranking, and final criterion ordering. Live Asta/Scholar observations were collected manually through their interfaces; no bulk Scholar scraping is included.

## Architecture

```mermaid
flowchart LR
 Q[Research question] --> P[LLM plan + user review]
 P --> R[arXiv + OpenAlex keyword + semantic search]
 R --> D[Deduplicate + RRF]
 D --> N[CPU cross-encoder]
 N --> C[Citation expansion]
 C --> E[LLM criterion assessment]
 E --> V[Independent quote check]
 V --> G{Coverage gap?}
 G -->|One bounded round| R2[Targeted semantic repair]
 R2 --> N2[Rerank + reassess]
 G -->|Complete or budget reached| O[Evidence ledger + exports + grounded Q&A]
 N2 --> O
 O --> S[Select up to four papers]
 S --> T[arXiv PDF excerpts or labelled abstract]
 T --> A[Hosted analysis + independent quotation checks]
 A --> U[Saved notes with source page links]
```

External documents and model output are untrusted. Metadata filters are rechecked after citation expansion. Keys never reach the browser. Workspace IDs are checked server-side, errors omit provider payloads, and CSV exports neutralize spreadsheet formula prefixes.

## Attribution

Inspired by the user's original Automated-Literature-Review-with-Multi-Agent-AI project; this is a fresh implementation. Dependencies keep their own licenses. OpenAlex data/API, Google Gemini, the MS MARCO cross-encoder, LangGraph, React, FastAPI, and LitSearch are credited in `docs/references.md`. Provider terms, data coverage, and third-party service availability still apply.

## December update: retrieval and deeper reading

- arXiv uses the official HTTPS equivalent of `http://export.arxiv.org/api/query`. Atom metadata is parsed into the same deduplicated candidate pool as OpenAlex.
- All arXiv network access is serialized with at least 3.1 seconds between requests. Search metadata is cached for 24 hours, readable PDF text for 14 days; temporary provider failures respect Retry-After and can use a labelled older search cache. No claim of unlimited or 429-free API access is made.
- Hosted requests are serialized, paced at a configurable 15-second minimum by default, and cached; failed models cool down before fallback. Neural query/document scores are also cached, so citation expansion can reuse previous inference.
- Reading is bounded to 20 MB and 60 extracted pages per PDF. Up to 48,000 characters per selected paper enter analysis, prioritizing experiments and retaining page boundaries. Image-only documents fall back to metadata.
- Analyses are workspace-isolated background jobs. Source quotations are independently matched to the selected paper text; incorrect passage labels are repaired only when an exact source passage is found. Cross-paper claims require evidence from at least two papers.
- Existing PostgreSQL tables are preserved; startup adds the `analyses` table. Use one app worker/replica for process-local queues and provider pacing.

Primary API documentation: https://info.arxiv.org/help/api/user-manual.html ; https://info.arxiv.org/help/api/tou.html . The archived November pilot describes the earlier implementation. The current six-page report and `evaluation/december/` preserve new cross-system observations, a frozen official LitSearch extension, a paired abstract/PDF audit study, and a rejected automatic-ranking experiment. These small studies do not establish overall superiority over Scholar or Asta.

## December 5 review and reproduction

The supplied brief was rechecked criterion by criterion; see `docs/acceptance-review.md`. The updated report has six main pages plus references. The silent MP4 is five minutes; the separate speaking script follows its timestamps.

```powershell
python -m pytest -q
python -m evaluation.december_metrics
python -m evaluation.december_metrics --extension
python -m evaluation.ranking_policy_replay
# Fresh API/inference runs require your own keys and a running local API:
python -m evaluation.run_december
python -m evaluation.run_december --extension
python -m evaluation.run_audit_study
```

Frozen search outputs are preserved and runners skip existing files. To obtain genuinely new runs, copy the protocol and runner to a separate evaluation directory; do not overwrite first observations. All Scholar/Asta observations were collected through their visible UIs. Scholar receives expert keyword queries and explicit year controls. The official extension includes one empty gold title: that task remains in the observations but is excluded from every system's exact-title metric denominator. No independent human relevance study or human time-saving study is claimed.

PDF contents are stored in the account-controlled database and require workspace authorization for download. Selected excerpts are sent to the configured hosted AI provider when analysis is requested. Source matching checks normalized quotation attribution, not entailment or research validity. The app does not execute instructions embedded in papers.
