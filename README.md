# TrustRAG Pro

Document Q&A agent built for **Future AGI Hacks (Track 05: Research and Knowledge Work)**.

People act on long policies and handbooks. An AI that invents or misquotes a number can cost someone a deadline or a claim. TrustRAG Pro answers only what it can verify verbatim from uploaded PDF, TXT, or Markdown files, and abstains when evidence is missing.

## Architecture
- **Frontend:** Streamlit (`frontend/app.py`) — upload/index files, run queries, inspect blocked claims, approve/reject claims, export `report.md`, view reliability metrics.
- **Backend:** FastAPI (`backend/main.py`) — document ingestion, hybrid search, two-layer verification agent, review audit log.
- **Retrieval:** BM25 (`rank-bm25`) + Gemini embeddings (`gemini-embedding-2`) merged with Reciprocal Rank Fusion. Uses ChromaDB by default, with a SQL-backed cosine fallback (`chunk_vectors` + NumPy) on hosts that block Chroma's native gRPC DLL.
- **Persistence:** SQLite for local development, PostgreSQL via `DATABASE_URL` or Docker Compose.
- **LLM:** `gemini-3.5-flash-lite` with retry/backoff for free-tier rate limits.
- **Observability & Evals:** Optional OpenTelemetry export to Future AGI (`FI_API_KEY`, `FI_SECRET_KEY`) and local scoring via `ai-evaluation`.

```mermaid
flowchart LR
  UI[Streamlit] --> API[FastAPI] --> P[Plan] --> R[Hybrid retrieval] --> D[Draft claims]
  D --> C[Code gate] --> M[Model check]
  M -->|nothing proved, once| W[Rewrite search] --> R
  M --> DB[(SQLite / PostgreSQL)] --> H[Human review]
```

## Live evaluation (`eval_results.md`)
Measured against `sample_policy.txt` using `gemini-3.5-flash-lite` and `gemini-embedding-2` (`python -m scripts.evaluate`):

| Question | Expected | Result | Blocked | Seconds |
|---|---|---|---:|---:|
| How many days of casual leave does an employee get? | 12 | pass | 0 | 7.2 |
| How early must planned leave be requested? | 7 | pass | 0 | 3.8 |
| When is a medical certificate needed for sick leave? | 3 | pass | 0 | 3.8 |
| How much earned leave can be carried forward? | 30 | pass | 0 | 3.6 |
| How many weeks of maternity leave are allowed? | abstain | pass | 0 | 23.3 |
| What is the work from home allowance? | abstain | pass | 0 | 15.1 |

**Result:** 6/6 passed (up from 5/6 on the first live run: Gemini initially wrote *"three consecutive days"* instead of *"3 consecutive days"*, so the drafting prompt in `backend/agent.py` was tightened to preserve digits verbatim from the quote).

## Run locally (Python 3.11 or 3.12)
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env      # add GEMINI_API_KEY from https://aistudio.google.com/apikey
python -m uvicorn backend.main:app
```

In a second terminal:
```powershell
.\.venv\Scripts\Activate.ps1
python -m streamlit run frontend/app.py
```

Open `http://localhost:8501` (API docs at `http://localhost:8000/docs`).

On macOS/Linux: `python3 -m venv .venv`, `source .venv/bin/activate`, and `cp .env.example .env`.

### Windows Smart App Control notes
- `backend/__init__.py` sets `DISABLE_SQLALCHEMY_CEXT=1` on Windows so SQLAlchemy runs in pure Python.
- `backend/retrieval.py` falls back to `sql-cosine` if `chromadb`'s `cygrpc` DLL is blocked.
- `requirements.txt` pins `litellm==1.79.3` to avoid an `ai-evaluation` (`openai<2`) vs `litellm` (`openai>=2.20`) dependency conflict.

## Deploy
- **Docker Compose (backend + frontend + PostgreSQL):**
  ```bash
  docker compose up --build
  ```
- **Cloud hosting (free tier):**
  1. Deploy the FastAPI backend on **Render** using `render.yaml` and set `GEMINI_API_KEY`.
  2. Deploy `frontend/app.py` on **Streamlit Community Cloud** and set `API_URL = "https://<your-render-service>.onrender.com"` in App Settings → Secrets.

## API
| Method | Route | Purpose |
|---|---|---|
| GET | `/health` | health, Gemini key status, active vector backend |
| POST, GET, DELETE | `/documents` | index, list, remove documents |
| POST | `/ask` | run the verification agent |
| GET | `/runs` | recent runs with review decisions |
| POST | `/runs/{id}/reviews` | approve or reject a claim |
| GET | `/stats` | reliability counts |

## Tests
```bash
python -m pytest tests -v --cov=backend   # 8 unit & API tests (mocked LLM, no key needed)
python -m scripts.evaluate                # live Gemini eval, writes eval_results.md
```

## Limits
- Scanned PDFs require OCR before indexing.
- The Layer 2 model check can still make mistakes; human approval is required before exporting `report.md`.
- `API_TOKEN` is a shared secret, not multi-user auth. Do not upload sensitive documents to a public instance.
- Free-tier Gemini enforces rate limits, so requests may take longer during retries.
