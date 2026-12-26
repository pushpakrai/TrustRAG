# TrustRAG Pro: a research agent that answers only what it can prove

Future AGI Hacks, Track 05: Research and knowledge work.

## Problem
People act on long policies and guidelines. A confident but wrong number can cost them a deadline or a claim.

## What it does
- Plans search queries, then runs hybrid search (BM25 + Gemini embeddings in ChromaDB).
- Drafts separate claims, each with an exact quote and page.
- **Layer 1, code:** blocks a missing quote, an unknown source or a number that is not in the quote.
- **Layer 2, model:** a second Gemini call checks that each quote supports its claim.
- If nothing survives, rewrites the search once, then abstains.
- A person approves or rejects each claim; only approved claims enter the report.
- A reliability dashboard counts answers, abstentions and blocked claims.

```mermaid
flowchart LR
  UI[Streamlit] --> API[FastAPI] --> P[Plan] --> R[Hybrid retrieval] --> D[Draft claims]
  D --> C[Code gate] --> M[Model check]
  M -->|nothing proved, once| W[Rewrite search] --> R
  M --> DB[(SQLite / PostgreSQL)] --> H[Human review]
```

## Run locally (Windows PowerShell, Python 3.11)
    py -3.11 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    Copy-Item .env.example .env      # add GEMINI_API_KEY (https://aistudio.google.com/apikey)
    uvicorn backend.main:app

In a second terminal (activate the venv again):

    streamlit run frontend/app.py

Open http://localhost:8501 and index `sample_policy.txt`. API docs: http://localhost:8000/docs

On macOS or Linux use `python3 -m venv .venv`, `source .venv/bin/activate` and `cp`.

## Run with Docker and PostgreSQL
    docker compose up --build

## API
| Method | Route | Purpose |
|---|---|---|
| POST, GET, DELETE | /documents | index, list, remove |
| POST | /ask | run the agent |
| GET | /runs | recent answers with reviews |
| POST | /runs/{id}/reviews | approve or reject a claim |
| GET | /stats | reliability counts |

## Test and evaluate
    python -m pytest -q                 # stand-in model, no key needed
    python -m scripts.evaluate          # live Gemini, writes eval_results.md

## Future AGI
Set `FI_API_KEY` and `FI_SECRET_KEY` to export spans for planning, retrieval, drafting and verification.
Answers are also scored with `ai-evaluation`. Without its `nli` extra this is a word-overlap estimate,
so treat it as a smoke check and use `scripts/evaluate.py` to measure behaviour.

## Limits
- Scanned PDFs need OCR.
- The model check can be wrong; that is why a person reviews claims.
- `API_TOKEN` is a shared password, not user accounts. Do not index private documents on a public deployment.
- Free-tier Gemini has rate limits, so a question can take longer while the client backs off.
