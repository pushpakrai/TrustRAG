# Demo video script (under 3 minutes)

Keep `sample_policy.txt` indexed before hitting Record. Avoid deleting documents inside the **Manage documents** expander during the recording.

1. **0:00 – 0:20 | The problem**
   - Show TrustRAG Pro home screen.
   - Say: *"AI agents can state a wrong number with full confidence. On a leave policy or deadline, that costs someone time or money. TrustRAG Pro is a research agent that answers only what it can prove."*
2. **0:20 – 0:55 | Supported answer with exact proof**
   - Click **Casual leave (supported)** → **Research and verify**.
   - Expand the citation to show the exact verbatim quote and page number (`page 1`).
   - Open **Agent steps** to show `plan → retrieve (hybrid) → draft → verify`.
3. **0:55 – 1:30 | Hallucination prevention & abstention**
   - Click **Maternity leave (abstain)** → **Research and verify**.
   - Show it returning `Insufficient verified evidence.`
   - Open **Agent steps** to point out the `rewrite` step: it searched again with synonyms before abstaining.
4. **1:30 – 2:00 | Human-in-the-loop review**
   - Switch to **Human review**.
   - Approve a verified claim and show **Download approved report** (`report.md`).
5. **2:00 – 2:30 | Reliability, real evals & fix story**
   - Switch to **Reliability** tab to show Runs, Answered, Abstained, and the blocked/review bar chart.
   - Open `eval_results.md`: explain the real **5/6 → 6/6** improvement with `gemini-3.5-flash-lite` after tightening the drafting prompt to preserve digits (`3`, not `three`).
6. **2:30 – 2:50 | Close**
   - Mention the two-layer gate (`backend/agent.py`), 8 passing automated tests (GitHub Actions CI), optional PostgreSQL via Docker Compose, and optional Future AGI tracing (`FI_API_KEY` / `FI_SECRET_KEY`).
