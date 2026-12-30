# 🛡️ TrustRAG Pro

**Evidence-grounded document research and verification workbench built with FastAPI, Streamlit, Gemini, and hybrid retrieval.**

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%20%7C%203.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)](https://streamlit.io/)
[![Google Gemini](https://img.shields.io/badge/Google%20Gemini-4285F4?style=for-the-badge&logo=googlegemini&logoColor=white)](https://ai.google.dev/)
[![ChromaDB](https://img.shields.io/badge/ChromaDB-FF6F00?style=for-the-badge)](https://www.trychroma.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-336791?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)](https://www.docker.com/)

---

## 🌐 Live Demo & Links

- **Live Web App (Streamlit Cloud):** https://trustrag-pro.streamlit.app/
- **Backend API Docs (Render):** https://trustrag-pro-api.onrender.com/docs
- **GitHub Repository:** https://github.com/pushpakrai/TrustRAG
- **YouTube Walkthrough:** https://youtu.be/2k6G47ji-Zw

> ⏱️ **Note:** The FastAPI backend runs on Render's free tier and may take ~30–50 seconds to wake on the first request after inactivity.

---

## 🎯 Problem Statement

People act on long policies, contracts, and handbooks. Standard RAG pipelines can paraphrase numbers or state unsupported claims with high confidence, which can cost a user a deadline or a claim. **TrustRAG Pro** answers only what it can prove verbatim from uploaded documents and abstains when evidence is missing.

---

## ✨ Core Features

- **🔒 Two-layer claim verification:**
  - **Layer 1 (deterministic code gate):** Requires every drafted claim to carry a verbatim substring quote from the retrieved passage and preserves all numeric values exactly.
  - **Layer 2 (model NLI check):** Verifies whether the cited quote actually entails the claim; unsupported claims are blocked and logged.
- **🔁 Self-correcting retrieval retry:** If zero claims survive verification, the agent rewrites the search queries once before abstaining.
- **🧪 Guard Lab (`/guard/check`):** Interactive tester for checking how Layer 1 catches fabricated quotes or altered numbers.
- **📊 Evaluation Studio (`/evaluations/*`):** Run real batches against the live agent pipeline, persist run history, compare baseline vs. current runs (improvements, regressions, pass-rate delta), and export results to CSV.
- **✅ Human Review & Export:** Analysts approve or reject individual verified claims with SQL persistence before exporting `report.md`.

---

## 🏗️ System Architecture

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

---

## 🧰 Technology Stack

| Layer | Technology | Role |
|---|---|---|
| **Frontend** | ![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?style=flat-square&logo=streamlit&logoColor=white) | 5-tab Evidence Intelligence Workspace (`frontend/app.py`, `evaluation/streamlit_page.py`) |
| **Backend API** | ![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white) | REST endpoints, auth middleware, evaluation runner (`backend/main.py`, `evaluation/router.py`) |
| **LLM & Embeddings** | ![Gemini](https://img.shields.io/badge/Gemini-4285F4?style=flat-square&logo=googlegemini&logoColor=white) | `gemini-3.5-flash-lite` + `gemini-embedding-2` |
| **Hybrid Retrieval** | `rank-bm25` + **ChromaDB** | BM25 + vector search fused via Reciprocal Rank Fusion (SQL/NumPy cosine fallback when gRPC is blocked) |
| **Persistence** | ![SQLite](https://img.shields.io/badge/SQLite-003B57?style=flat-square&logo=sqlite&logoColor=white) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-336791?style=flat-square&logo=postgresql&logoColor=white) | SQLAlchemy ORM (`DATABASE_URL`) + evaluation history (`EVAL_DB_PATH`) |
| **Observability & Evals** | Future AGI + `ai-evaluation` | OpenTelemetry tracing (`FI_API_KEY`, `FI_SECRET_KEY`) + `faithfulness` / `claim_support` with lexical fallback |

---

## ⚙️ Local Installation

Requires **Python 3.11 or 3.12**.

```powershell
git clone https://github.com/pushpakrai/TrustRAG.git
cd TrustRAG
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

On macOS / Linux:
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

---

## 🔑 Gemini API Configuration

Add your key to `.env` (never commit `.env`):
```env
GEMINI_API_KEY=your_gemini_api_key
API_TOKEN=optional_shared_secret
```
When deploying Streamlit Community Cloud separately from Render, set `API_URL` and `API_TOKEN` in Streamlit Secrets (keep `GEMINI_API_KEY` on the backend only).

---

## 📡 API Documentation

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

---

## 🧪 Evaluation Methodology

1. **Automated QA regression suite (`tests/test_app.py`):** 14 tests using a deterministic `FakeGemini` stub covering ingestion, duplicate detection, deletion, Layer 1 numeric blocking, Layer 2 model rejection, abstention after retry, `API_TOKEN` enforcement, `/guard/check`, human review persistence, evaluation run comparison, and CSV/Markdown exports.
2. **Live Gemini evaluation (`scripts/evaluate.py`):** Runs against `sample_policy.txt` (`gemini-3.5-flash-lite` + `gemini-embedding-2`) and writes `eval_results.md` (6/6 passed: 4 grounded numeric answers, 2 out-of-scope abstentions).
3. **Evaluation Studio:** Runs real batches through `agent.ask` and records `passed`, `failed`, and `error` counts separately without simulated scores.

---

## ✅ Testing & CI

```bash
python -m pytest tests -v --cov=backend
python -m scripts.evaluate
```
GitHub Actions runs `pytest` on every push and pull request. See [CONTRIBUTING.md](CONTRIBUTING.md) before opening a PR.

---

## 🚀 Deployment

- **Docker Compose (local full stack with PostgreSQL):**
  ```bash
  docker compose up --build
  ```
- **Render + Streamlit Community Cloud:**
  - Backend deploys via `render.yaml` (`uvicorn backend.main:app --host 0.0.0.0 --port $PORT`).
  - Frontend deploys `frontend/app.py` with `API_URL` and `API_TOKEN` configured in Streamlit Secrets.

---

## ⚠️ Known Limitations

- Scanned PDFs require OCR prior to ingestion.
- Layer 2 NLI verification relies on an LLM and is not infallible; human sign-off is required before exporting reports.
- `API_TOKEN` is a shared secret rather than multi-user RBAC; do not upload confidential files to a public demo instance.
- Render free-tier instances sleep after inactivity, and free-tier Gemini keys are subject to rate limits.
- Default SQLite storage on Render's ephemeral disk resets on redeploy unless `DATABASE_URL` / `EVAL_DB_PATH` points to persistent storage.

---

## 🏆 Future AGI Hacks Submission

- **Problem Statement:** Research and knowledge work
- **Track:** Best agent for a real job
- **Submission Portal:** https://spaces.geekroom.co.in/dashboard/future-agi-hacks?tab=submissions
