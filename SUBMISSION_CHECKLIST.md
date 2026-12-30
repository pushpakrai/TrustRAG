# TrustRAG Pro — Hackathon Submission Checklist

**Event:** Future AGI Hacks (Track 05: Research and Knowledge Work)  
**Deadline:** 7 January 2027, 11:59 PM IST

## Application & Engineering (Verified)
- [x] **FastAPI backend** (`/health`, `/documents`, `/ask`, `/runs`, `/runs/{id}/reviews`, `/stats`)
- [x] **Streamlit frontend** (`Research`, `Human review`, and `Reliability` tabs)
- [x] **Hybrid retrieval** (BM25 + `gemini-embedding-2` 3072-dim vectors via RRF; ChromaDB primary with SQL cosine fallback)
- [x] **Two-layer verification** (Layer 1 deterministic quote/number gate + Layer 2 batched `gemini-3.5-flash-lite` verification)
- [x] **Self-correction & abstention** (query rewrite retry once, then `Insufficient verified evidence.`)
- [x] **Automated tests:** `python -m pytest tests -q` — 8/8 passing
- [x] **Live Gemini evaluation:** `python -m scripts.evaluate` — 6/6 passing (`eval_results.md`, improved from 5/6 after preserving digits in drafted claims)
- [x] **GitHub Actions CI:** passing on `main`
- [x] **No secrets committed:** `.env` and `data/` excluded via `.gitignore`

## Submission Form Values (Spaces)
- **Problem statement:** `Research and knowledge work`
- **Project name:** `TrustRAG Pro: answers that show their proof`
- **GitHub repository:** `https://github.com/pushpakrai/TrustRAG`
- **Problem description:**
  > People act on long policies and guidelines, where a confident wrong number can cost them a deadline or a claim. TrustRAG Pro is a research agent that answers only what it can prove from uploaded PDF, TXT, or Markdown files. It plans searches, runs hybrid BM25 and Gemini embedding retrieval (ChromaDB with SQL cosine fallback), and drafts claims with exact quotes. Deterministic code checks block missing quotes and unsupported numbers, and a second Gemini check rejects claims the quote does not support. If nothing passes, it rewrites the search once, then abstains. Reviewers approve each claim before exporting the report, and runs are stored in SQLite or PostgreSQL with a reliability dashboard. Verified runs also integrate with Future AGI tracing and evaluation.
- **Demo video:** Public YouTube, Loom, or Google Drive link (under 3 minutes; see `DEMO_SCRIPT.md`)
- **Live link / Presentation:** Optional

## Final Pre-Submit Steps
- [ ] Record and upload the 2–3 minute demo video (set visibility to anyone with the link)
- [ ] Optional (bonus points): Add `FI_API_KEY` and `FI_SECRET_KEY` to `.env`, capture a Future AGI trace screenshot, and add it to `README.md`
- [ ] Submit the Spaces form before **7 Jan 2027, 11:59 PM IST**

## Rollback Plan (If a Release Regression Occurs)
1. **Identify last known-good commit:** Run `git log -n 5 --oneline` (e.g. `efa2b44` or `945edb9`).
2. **Revert cleanly without rewriting shared history:**
   ```bash
   git revert <bad_commit_sha> --no-edit
   git push origin main
   ```
3. **Render & Streamlit Cloud recovery:** Both platforms auto-deploy from `main`. If Render fails a build, open the Render dashboard → **Deploys** → **Rollback to** the previous healthy deploy.
4. **Verify health after rollback:** Confirm `GET https://trustrag-pro-api.onrender.com/health` returns `{"ok":true}` and `python -m pytest tests -v` passes locally.
