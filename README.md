# TrustRAG Pro

Evidence-grounded document research and verification workbench built with FastAPI, Streamlit, Gemini, and hybrid retrieval.

## Live demo
- **Web App (Streamlit Cloud):** https://trustrag-pro.streamlit.app/
- **Backend API Docs (Render):** https://trustrag-pro-api.onrender.com/docs
- **GitHub Repository:** https://github.com/pushpakrai/TrustRAG

> Note: The backend runs on Render's free tier and may take ~30–50 seconds to wake on the first request after inactivity.

## Problem statement
People act on long policies, contracts, and handbooks. Standard RAG pipelines can paraphrase numbers or state unsupported claims with high confidence, which can cost a user a deadline or a claim. TrustRAG Pro answers only what it can prove verbatim from uploaded documents and abstains when evidence is missing.

## Features
- **Two-layer claim verification:**
  - **Layer 1 (deterministic code gate):** Requires every drafted claim to carry a verbatim substring quote from the retrieved passage and preserves all numeric values exactly.
  - **Layer 2 (model NLI check):** Verifies whether the cited quote actually entails the claim; unsupported claims are blocked and logged.
- **Self-correcting retrieval retry:** If zero claims survive verification, the agent rewrites the search queries once before abstaining.
- **Guard Lab (`/guard/check`):** Interactive tester for checking how Layer 1 catches fabricated quotes or altered numbers.
- **Evaluation Studio (`/evaluations/*`):** Run real batches against the live agent pipeline, persist run history, compare baseline vs. current runs (improvements, regressions, pass-rate delta), and export results to CSV.
- **Human Review & Export:** Analysts approve or reject individual verified claims before exporting `report.md`.

## System architecture

```mermaid
flowchart LR
  UI[Streamlit UI] --> API[FastAPI Backend]
  API --> P[Query Planner]
  P --> R[Hybrid Retrieval: BM25 + Gemini Embeddings]
  R --> D[Claim Drafter]
  D --> C[Layer 1: Verbatim Quote & Numeric Gate]
  C --> M[Layer 2: NLI Model Check]
  M -->|0 claims verified, retry once| W[Query Rewriter] --> R
  M --> DB[(SQLite / PostgreSQL)]
  DB --> H[Human Review & Report Export]
```

## Technology stack
- **Frontend:** Streamlit (`frontend/app.py`, `evaluation/streamlit_page.py`)
- **Backend:** FastAPI + Uvicorn (`backend/main.py`, `evaluation/router.py`)
- **LLM & Embeddings:** Google Gemini (`gemini-3.5-flash-lite`, `gemini-embedding-2`)
- **Retrieval:** Hybrid BM25 (`rank-bm25`) + vector search (ChromaDB primary, SQL/NumPy cosine fallback on hosts where native gRPC is blocked) fused via Reciprocal Rank Fusion
- **Persistence:** SQLAlchemy (SQLite locally, PostgreSQL via `DATABASE_URL` or Docker Compose) + SQLite evaluation history (`EVAL_DB_PATH`)
- **Observability & Evaluation:** Future AGI OpenTelemetry tracing (`FI_API_KEY`, `FI_SECRET_KEY`) and `ai-evaluation` (`faithfulness`, `claim_support`) with lexical-overlap fallback when native DLLs are blocked

## Installation
Requires Python 3.11 or 3.12.

```powershell
git clone https://github.com/pushpakrai/TrustRAG.git
cd TrustRAG
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

On macOS/Linux:
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Start the backend and frontend in separate terminals:
```bash
python -m uvicorn backend.main:app --port 8000
python -m streamlit run frontend/app.py
```

Open `http://localhost:8501` (FastAPI docs at `http://localhost:8000/docs`).

## Gemini API configuration
Add your key to `.env` (never commit `.env`):
```env
GEMINI_API_KEY=your_gemini_api_key
API_TOKEN=optional_shared_secret
```
When deploying Streamlit Community Cloud separately from Render, set `API_URL` and `API_TOKEN` in Streamlit Secrets (keep `GEMINI_API_KEY` on the backend only).

## API documentation
| Method | Route | Description |
|---|---|---|
| `GET` | `/` | Service metadata |
| `GET` | `/health` | Backend health, Gemini key status, active vector backend |
| `POST`, `GET`, `DELETE` | `/documents`, `/documents/{doc_id}` | Index, list (with chunk counts), and delete documents |
| `POST` | `/ask` | Run the multi-stage verification agent |
| `POST` | `/guard/check` | Test Layer 1 verbatim quote & numeric gate |
| `GET` | `/runs` | List recent runs and review decisions |
| `POST` | `/runs/{run_id}/reviews` | Approve or reject a verified claim |
| `GET` | `/stats` | Aggregate run and claim counts |
| `POST`, `GET` | `/evaluations/runs`, `/evaluations/runs/{run_id}` | Execute and inspect real evaluation batches |
| `GET` | `/evaluations/compare` | Compare baseline and current evaluation runs |

## Evaluation methodology
1. **Unit & API regression suite (`tests/test_app.py`):** Uses a deterministic `FakeGemini` stub to verify ingestion, duplicate detection, deletion, Layer 1 numeric blocking, Layer 2 model rejection, abstention after retry, `API_TOKEN` enforcement, `/guard/check`, and `/evaluations/*`.
2. **Live Gemini evaluation (`scripts/evaluate.py`):** Runs against `sample_policy.txt` (`gemini-3.5-flash-lite` + `gemini-embedding-2`) and writes `eval_results.md` (6/6 passed: 4 grounded numeric answers, 2 out-of-scope abstentions).
3. **Evaluation Studio:** Runs real batches through `agent.ask` and records `passed`, `failed`, and `error` counts separately without simulated scores.

## Testing and CI
```bash
python -m pytest tests -v --cov=backend
python -m scripts.evaluate
```
GitHub Actions runs `pytest` on every push and pull request.

## Deployment
- **Docker Compose (local full stack with PostgreSQL):**
  ```bash
  docker compose up --build
  ```
- **Render + Streamlit Community Cloud:**
  - Backend deploys via `render.yaml` (`uvicorn backend.main:app --host 0.0.0.0 --port $PORT`).
  - Frontend deploys `frontend/app.py` with `API_URL` and `API_TOKEN` configured in Streamlit Secrets.

## Known limitations
- Scanned PDFs require OCR prior to ingestion.
- Layer 2 NLI verification relies on an LLM and is not infallible; human sign-off is required before exporting reports.
- `API_TOKEN` is a shared secret rather than multi-user RBAC; do not upload confidential files to a public demo instance.
- Render free-tier instances sleep after inactivity, and free-tier Gemini keys are subject to rate limits.
- Default SQLite storage on Render's ephemeral disk resets on redeploy unless `DATABASE_URL` / `EVAL_DB_PATH` points to persistent storage.

## Future AGI Hacks submission
- **Track:** 05 — Research and Knowledge Work
- **Positioning:** TrustRAG Pro — Evidence-Grounded AI Research & Reliability Workbench
- **Submission portal:** https://spaces.geekroom.co.in/dashboard/future-agi-hacks?tab=submissions
