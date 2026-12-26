# TrustRAG Pro: a research agent that answers only what it can prove

**Future AGI Hacks — Track 05: Research and Knowledge Work**

## Problem
People act on long policies and guidelines. A confident but wrong number from an AI can cost them a deadline or a claim. TrustRAG Pro answers only what it can prove verbatim from uploaded documents, and abstains when it cannot.

## What it does
- **Query planning & hybrid retrieval:** Plans search queries and runs hybrid search combining **BM25** keyword ranking and **Gemini embeddings (`gemini-embedding-2`, 3072-dim)** fused via Reciprocal Rank Fusion (RRF). Uses **ChromaDB** as the primary vector store, with an automatic SQL-backed exact cosine fallback (NumPy) on hosts where OS policy blocks ChromaDB's native gRPC DLL.
- **Claim drafting:** Drafts separate one-sentence claims with exact quotes and page citations using **Gemini (`gemini-3.5-flash-lite`)**.
- **Layer 1 — Deterministic code gate:** Blocks any claim citing an unretrieved passage, a missing or too-short quote, or any number not present in the quote.
- **Layer 2 — Independent model verification:** A second Gemini call checks in a single batched request that each quote alone supports its claim and answers the question.
- **Self-correction & abstention:** If zero claims survive verification, the agent rewrites search queries with synonyms once, retries retrieval, and abstains (`Insufficient verified evidence.`) if nothing passes.
- **Human-in-the-loop review:** Reviewers approve or reject each claim before exporting verified claims to `report.md`.
- **Reliability dashboard & audit log:** Persists documents, chunks, runs, and human review decisions in **SQLite** (local dev) or **PostgreSQL** (`DATABASE_URL` / Docker Compose).

```mermaid
flowchart LR
  UI[Streamlit] --> API[FastAPI] --> P[Plan] --> R[Hybrid retrieval] --> D[Draft claims]
  D --> C[Code gate] --> M[Model check]
  M -->|nothing proved, once| W[Rewrite search] --> R
  M --> DB[(SQLite / PostgreSQL)] --> H[Human review]
```

## Live evaluation (`eval_results.md`)
Evaluated live against `sample_policy.txt` using `gemini-3.5-flash-lite` and `gemini-embedding-2` (run via `python -m scripts.evaluate`):

| Question | Expected | Result | Blocked | Seconds |
|---|---|---|---:|---:|
| How many days of casual leave does an employee get? | 12 | pass | 0 | 7.2 |
| How early must planned leave be requested? | 7 | pass | 0 | 3.8 |
| When is a medical certificate needed for sick leave? | 3 | pass | 0 | 3.8 |
| How much earned leave can be carried forward? | 30 | pass | 0 | 3.6 |
| How many weeks of maternity leave are allowed? | abstain | pass | 0 | 23.3 |
| What is the work from home allowance? | abstain | pass | 0 | 15.1 |

**Passed 6 of 6** (up from 5/6 on the first live run).

**What the evaluation caught and fixed:** On the first live run, Gemini correctly answered the sick-leave question but wrote *"three consecutive days"* instead of *"3 consecutive days"*. That failed the digit check and exposed a subtle numeric-gating gap for spelled-out numbers. Updating the drafting prompt in `backend/agent.py` to preserve numbers as digits matching the quote brought live evaluation to **6/6**.

> Note: This is a small 6-question smoke benchmark on `sample_policy.txt`, not a comprehensive accuracy claim on arbitrary PDFs.

## Run locally (Windows, Python 3.11)
> Requires **Python 3.11 or 3.12** (some dependencies such as `onnxruntime` do not ship wheels for Python 3.15).

In **PowerShell**:
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env      # add GEMINI_API_KEY from https://aistudio.google.com/apikey
python -m uvicorn backend.main:app
```

If `py -3.11` is not found, call Python 3.11 directly, e.g.:
```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe" -m venv .venv
```

In a **second terminal** (activate `.venv` again):
```powershell
.\.venv\Scripts\Activate.ps1
python -m streamlit run frontend/app.py
```

In **Command Prompt (`cmd.exe`)**, use `.venv\Scripts\activate.bat` instead of `Activate.ps1`, and `if not exist .env copy .env.example .env`.

Open http://localhost:8501, index `sample_policy.txt`, and use the quick demo buttons. FastAPI docs: http://localhost:8000/docs

On macOS or Linux: `python3 -m venv .venv`, `source .venv/bin/activate`, and `cp .env.example .env`.

### Windows Smart App Control compatibility
Some Windows 11 machines enforce Smart App Control / WDAC policies that block unsigned native `.pyd` extensions:
- `backend/__init__.py` sets `DISABLE_SQLALCHEMY_CEXT=1` by default on Windows so SQLAlchemy runs in pure Python.
- `backend/retrieval.py` transparently falls back to SQL-backed exact cosine vector search (`chunk_vectors` + NumPy) if `chromadb`'s native `grpcio` DLL is blocked.
- `requirements.txt` pins `litellm==1.79.3` to avoid an `ai-evaluation==1.1.0` (`openai<2`) vs modern `litellm` (`openai>=2.20`) dependency conflict that otherwise forces a Rust source build.

## Run with Docker and PostgreSQL
```bash
docker compose up --build
```

## API
| Method | Route | Purpose |
|---|---|---|
| GET | `/health` | health, Gemini key status, active vector backend |
| POST, GET, DELETE | `/documents` | index, list, remove documents |
| POST | `/ask` | run the full agent loop |
| GET | `/runs` | recent runs with human review states |
| POST | `/runs/{id}/reviews` | approve or reject a specific claim |
| GET | `/stats` | reliability counts |

## Test and evaluate
```bash
python -m pytest tests -v --cov=backend   # 8 unit & API tests with stand-in model (no key needed)
python -m scripts.evaluate                # live Gemini benchmark, writes eval_results.md
```

## Future AGI tracing and evaluation
- Set `FI_API_KEY` and `FI_SECRET_KEY` in `.env` to export OpenTelemetry spans (`plan`, `retrieval`, `claim_generation`, `claim_verification`) via `fi-instrumentation-otel`.
- Verified answers are scored locally with `ai-evaluation` (`faithfulness` and `claim_support`). If local Future AGI metrics cannot load on a host (for example, when OS policy blocks `Levenshtein`'s native DLL), `backend/evaluation.py` reports the exact error honestly and displays a clearly labeled lexical-overlap fallback estimate.

## Limits
- Scanned PDFs need OCR before indexing.
- The Layer 2 model checker can still make mistakes; human review in the **Human review** tab is required before exporting.
- `API_TOKEN` is a shared password, not multi-user authentication. Do not index private documents on a public deployment.
- Free-tier Gemini enforces rate limits, so questions may take longer while `backend/llm.py` retries with backoff.
