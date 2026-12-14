# PaperTrail 2.0

Search arXiv and OpenAlex with bidirectional citation snowballing, then audit full-text PDFs with **two-stage adversarial entailment verification**, map claims, conflicts and research gaps in a **provenance-backed Research Evidence Graph**, and ask page-cited questions in **Ask Papers**. A pinned local CPU int8 GTE ModernBERT ONNX cross-encoder handles candidate reranking, neural PDF page selection, and counter-evidence passage retrieval; a hosted Gemini model handles planning, entailment critique, Q&A, and graph extraction. Accessible Day (white/blue) and Night (navy/blue) themes.

**Live app (Vercel):** https://papertrail-six-kappa.vercel.app *(migrated from Railway after free-trial expiry; runs on Vercel Services + Fluid Compute + Neon Postgres)*

[Watch the 5-minute narrated live navigation demo](docs/PaperTrail-Feature-Tour.mp4) · [Final research report (8 pages + refs)](docs/PaperTrail-Research-Report.pdf) · [Historical pilot report](docs/archive/PaperTrail-Pilot-2026-11-25.pdf)

## What works in PaperTrail 2.0

- **Bidirectional citation snowballing & transparent discovery:** arXiv Atom + OpenAlex keyword & semantic search, DOI/title deduplication, RRF, pinned local CPU GTE-ModernBERT reranking, **backward & forward citation expansion**, Why-Ranked provenance pills, explicit **Search Goal** (`Explore a topic` / `Find a specific paper`) on the main search bar, and a **Compare Table** view alongside paper cards.
- **Layout-aware neural PDF reading:** PyMuPDF extraction (with pypdf fallback) detecting section roles (`Abstract`, `Related Work`, `Method`, `Experiments`, `Limitations`, `References`) and tables, paired with local CPU GTE-ModernBERT ONNX passage selection (**8/10 vs 3/10** tight-budget gold-page recall at zero extra LLM cost).
- **Two-stage adversarial entailment & counter-evidence audit:** Stage-1 full-text PDF checks + Stage-2 isolated entailment critic inspecting surrounding paragraph context, Related Work misattribution cues, and a cross-encoder-retrieved counter-passage. Evaluated on 30 multi-domain checks across 6 papers (**29/30 vs 21/30** abstract-only, +26.7 pp) and a 12-case adversarial verbatim-quote stress test (**12/12 vs 6/12** quote-only, 0 false accepts).
- **Provenance-backed Research Evidence Graph:** Extracts typed `Paper`, `Method`, `Dataset`, `Claim`, and `Limitation` nodes with deterministic ungrounded pruning, an interactive **Conflict Radar** (verified opposing quotes from both papers), a **Method × Dataset Coverage & Gap Matrix** with one-click follow-up search, and Graph JSON / Mermaid export.
- **Ask Papers (live grounded Q&A) & complete PDF lifecycle:** Live full-PDF or abstract Q&A with highlighted quote context, private PDF upload (up to 20 PDFs / 20 MB each), storage quota meter, table/coverage counts, workspace-scoped `DELETE /api/documents/{id}`, and BibTeX / CSV / JSON exports.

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

Production deployment runs on **Vercel** (`nguyn-99ea/papertrail`, live at https://papertrail-six-kappa.vercel.app) using **Vercel Services** (Vite SPA frontend + FastAPI Python 3.12 Fluid Compute backend) and a managed **Neon Postgres** database (`papertrail-db`) provisioned via Vercel Marketplace.

## Deploy on Vercel

`vercel.json` configures two coupled Vercel Services (`frontend` for Vite and `backend` for FastAPI on Fluid Compute with 300s max duration and `VERCEL_SUPPORT_LARGE_FUNCTIONS=1`):

```bash
npm i -g vercel
vercel login
vercel link --yes --project papertrail
vercel install neon --name papertrail-db --billing-plan free_v3 --meta region=iad1 --meta auth=false
# Add private API keys as Vercel Secrets / Config:
# OPENALEX_API_KEY, LLM_API_KEY, LLM_BASE_URL, LLM_MODEL, LLM_FALLBACK_MODEL, VERCEL_SUPPORT_LARGE_FUNCTIONS=1
vercel --prod
```

On Vercel (`VERCEL=1`), searches and analyses use serverless-safe inline execution endpoints (`/api/runs/{id}/execute` and `/api/runs/{id}/analysis/{note_id}/execute`) inside active Fluid Compute invocations while the UI polls Neon Postgres every 2 seconds for live step progress. Model weights cache under `/tmp/hf_models`, and direct PDF uploads are bounded to 4 MB to fit Vercel's 4.5 MB request body cap.

## Deploy with Docker (self-hosted / container)

The multistage `Dockerfile` builds React and installs ONNX Runtime for CPU inference (model weights pinned to revision `f7481e6055501a30fb19d090657df9ec1f79ab2c`). Provide `DATABASE_URL`, `OPENALEX_API_KEY`, `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`, and `LLM_FALLBACK_MODEL` via environment variables. Health check: `/api/status`. When self-hosting with local in-process queues, run one application worker/replica. No database credentials or model keys are embedded in the image.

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

## December 6 (v2) review and reproduction

All December 5 baselines remain preserved unmodified under `evaluation/december/`. PaperTrail 2.0 multi-domain, adversarial stress-test, Research Evidence Graph, and neural passage-selection evaluations live under `evaluation/v2/`.

```powershell
python -m pytest -q
python -m evaluation.december_metrics
python -m evaluation.december_metrics --extension
python -m evaluation.ranking_policy_replay
# PaperTrail 2.0 evaluations (require user-owned keys in private .env for fresh runs):
python -m evaluation.v2.run_v2_suite
python -m evaluation.v2.run_adversarial_stress
python docs/build_submission.py
```

Frozen search outputs are preserved and runners skip existing files. To obtain genuinely new runs, copy the protocol and runner to a separate evaluation directory; do not overwrite first observations. All Scholar/Asta observations were collected through their visible UIs. Scholar receives expert keyword queries and explicit year controls. The official extension includes one empty gold title: that task remains in the observations but is excluded from every system's exact-title metric denominator. No independent human relevance study or human time-saving study is claimed.

PDF contents are stored in the account-controlled database and require workspace authorization for download. Selected excerpts are sent to the configured hosted AI provider when analysis is requested. Source matching checks normalized quotation attribution, not entailment or research validity. The app does not execute instructions embedded in papers.
