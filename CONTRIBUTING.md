# Contributing to TrustRAG Pro

Thank you for contributing to **TrustRAG Pro**. Please follow these guidelines to keep the verification guarantees, tests, and UI consistent.

## 1. Local Setup

Requires **Python 3.11 or 3.12**.

```bash
git clone https://github.com/pushpakrai/TrustRAG.git
cd TrustRAG
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

## 2. Branching & Pull Requests

1. Pull the latest `main` before creating a branch:
   ```bash
   git checkout main
   git pull origin main
   git checkout -b feat/your-change
   ```
2. Keep changes focused and modular:
   - Backend API & persistence: `backend/`
   - Evaluation Studio & exports: `evaluation/`
   - Streamlit UI: `frontend/`
   - Automated tests: `tests/`
3. Never commit `.env`, API keys, or local `data/` SQLite/ChromaDB artifacts.

## 3. Running Tests Before Opening a PR

All pull requests must pass syntax validation and the deterministic `pytest` suite (no live Gemini key required):

```bash
python -m compileall -q backend frontend evaluation scripts tests
python -m pytest tests -v
```

If you modify agent prompts or retrieval logic, also run the live evaluation script with your `GEMINI_API_KEY` set:

```bash
python -m scripts.evaluate
```

## 4. Engineering Standards

- **No fabricated metrics:** Evaluation Studio and Reliability metrics must reflect real persisted runs (`passed`, `failed`, `errors`).
- **Auth consistency:** Protect any new FastAPI endpoints with `protected` (`Depends(auth)`) and send `X-API-Token` from the frontend.
- **Design consistency:** Follow [DESIGN.md](DESIGN.md) (`#0B0F17` charcoal background, `#10B981` emerald accent, clean developer-workbench layout).
