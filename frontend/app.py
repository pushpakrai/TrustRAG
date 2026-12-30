import os
from pathlib import Path
import sys
import requests
import streamlit as st
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation.streamlit_page import render_evaluation_studio

load_dotenv()


def _cfg(name, default=""):
    val = os.getenv(name)
    if val:
        return val
    try:
        return st.secrets.get(name, default)
    except Exception:
        return default


API = _cfg("API_URL", "http://localhost:8000").rstrip("/")
HEADERS = {"X-API-Token": _cfg("API_TOKEN", "")}


def call(method, route, **kwargs):
    try:
        reply = requests.request(method, API + route, headers=HEADERS, timeout=300, **kwargs)
        if reply.ok:
            return reply.json()
        st.error(reply.json().get("detail", reply.text))
    except (requests.RequestException, ValueError):
        st.error("Backend is not reachable. Start it with: uvicorn backend.main:app")
    return None


st.set_page_config(page_title="TrustRAG Pro — Verifiable Document Agent", layout="wide")

st.markdown(
    """
    <style>
      .block-container { padding-top: 2rem; padding-bottom: 3rem; max-width: 1180px; }
      .hero-title { font-size: 2rem; font-weight: 700; letter-spacing: -0.02em; margin-bottom: 0.25rem; }
      .hero-sub { color: #9CA3AF; font-size: 0.98rem; margin-bottom: 1.25rem; }
      .pill-ok { display: inline-block; padding: 0.2rem 0.65rem; border-radius: 999px; font-size: 0.78rem;
                 font-weight: 600; background: rgba(16,185,129,0.14); color: #34D399; border: 1px solid rgba(16,185,129,0.35); }
      .pill-warn { display: inline-block; padding: 0.2rem 0.65rem; border-radius: 999px; font-size: 0.78rem;
                   font-weight: 600; background: rgba(245,158,11,0.14); color: #FBBF24; border: 1px solid rgba(245,158,11,0.35); }
      .evidence-card { border: 1px solid #1F2937; background: #111827; border-radius: 10px;
                       padding: 0.95rem 1.1rem; margin-bottom: 0.75rem; }
      .evidence-meta { font-size: 0.8rem; color: #9CA3AF; margin-bottom: 0.35rem; }
      .evidence-claim { font-size: 0.98rem; font-weight: 500; color: #F3F4F6; margin-bottom: 0.5rem; }
      .evidence-quote { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.84rem;
                        color: #D1D5DB; background: #0B0F17; border-left: 3px solid #10B981;
                        padding: 0.55rem 0.75rem; border-radius: 4px; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div style="display:flex;align-items:center;gap:12px;margin-bottom:4px;">
      <svg width="34" height="34" viewBox="0 0 36 36" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
        <path d="M18 3L31 10.5V25.5L18 33L5 25.5V10.5L18 3Z" stroke="#10B981" stroke-width="2.2" fill="#121826"/>
        <path d="M11.5 14.5L18 18L24.5 14.5M11.5 20L18 23.5L24.5 20" stroke="#10B981" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
      </svg>
      <div>
        <div class="hero-title" style="margin:0;">TrustRAG Pro</div>
        <div class="hero-sub" style="margin:0;">Evidence Intelligence Workspace — every claim must pass verbatim quote, numeric, and NLI verification.</div>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.subheader("Knowledge Base")
    sample_path = Path("sample_policy.txt")
    if sample_path.exists() and st.button("Load sample policy", use_container_width=True):
        with st.spinner("Indexing sample_policy.txt"):
            res = call("POST", "/documents", files={"file": ("sample_policy.txt", sample_path.read_bytes())})
            if res:
                if res.get("duplicate"):
                    st.info("sample_policy.txt already indexed.")
                else:
                    st.success(f"Indexed sample_policy.txt ({res.get('chunks', 0)} chunks)")
                st.rerun()

    files = st.file_uploader("Upload PDF, TXT or MD", type=["pdf", "txt", "md"], accept_multiple_files=True)
    if st.button("Index uploaded files", use_container_width=True) and files:
        for f in files:
            with st.spinner(f"Indexing {f.name}"):
                res = call("POST", "/documents", files={"file": (f.name, f.getvalue())})
                if res:
                    if res.get("duplicate"):
                        st.info(f"Already indexed {f.name} (skipped)")
                    else:
                        st.success(f"Indexed {f.name} ({res.get('chunks', 0)} chunks)")
        st.rerun()

    documents = call("GET", "/documents") or []
    options = {f'{d["name"]} · {d.get("chunks", "?")} chunks ({d["id"][:6]})': d["id"] for d in documents}
    chosen = st.multiselect("Active scope", list(options), default=list(options))
    if chosen:
        with st.expander("Manage documents"):
            confirm_delete = st.checkbox(f"Confirm deleting {len(chosen)} selected document(s)")
            if st.button("Delete selected", disabled=not confirm_delete, use_container_width=True):
                for name in chosen:
                    call("DELETE", f"/documents/{options[name]}")
                st.rerun()

    health = call("GET", "/health")
    if health:
        st.divider()
        st.caption(
            f"API: online · Gemini: {'ready' if health.get('gemini_configured') else 'missing'} · "
            f"Vectors: {health.get('vector_backend', 'unknown')}"
        )

research, guard_lab, eval_studio, review, reliability = st.tabs(
    ["Research & Verify", "Guard Lab", "Evaluation Studio", "Human Review & Export", "Reliability & Setup"]
)

with research:
    st.caption("Sample policy prompts:")
    q1, q2, q3, q4 = st.columns(4)
    if q1.button("Casual leave (12d)", use_container_width=True):
        st.session_state.question_input = "How many days of casual leave does an employee get?"
    if q2.button("Bereavement & holidays", use_container_width=True):
        st.session_state.question_input = "How many days of bereavement leave and public holidays are offered?"
    if q3.button("Probation rules", use_container_width=True):
        st.session_state.question_input = "Can employees on probation use earned leave?"
    if q4.button("Maternity (abstain)", use_container_width=True):
        st.session_state.question_input = "How many weeks of maternity leave are allowed?"

    question = st.text_area(
        "Ask a grounded question",
        key="question_input",
        placeholder="e.g. When is a medical certificate required for sick leave?",
        height=90,
    )
    if st.button("Research and verify", type="primary") and question.strip():
        if not chosen:
            st.warning("Load or upload at least one document in the sidebar first.")
        else:
            with st.spinner("Planning queries, running hybrid search, and verifying claims..."):
                st.session_state.result = call(
                    "POST", "/ask", json={"question": question, "document_ids": [options[n] for n in chosen]}
                )

    result = st.session_state.get("result")
    if result:
        verified = result["status"] == "verified"
        badge = '<span class="pill-ok">VERIFIED</span>' if verified else '<span class="pill-warn">ABSTAINED</span>'
        st.markdown(f"{badge} &nbsp; **Run `{result['id'][:8]}`**", unsafe_allow_html=True)
        (st.success if verified else st.warning)(result["answer"])

        if result["citations"]:
            st.markdown("#### Supporting Evidence")
            for c in result["citations"]:
                st.markdown(
                    f"""
                    <div class="evidence-card">
                      <div class="evidence-meta">{c["document"]} · Page {c["page"]}</div>
                      <div class="evidence-claim">{c["claim"]}</div>
                      <div class="evidence-quote">"{c["quote"]}"</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        col_a, col_b = st.columns(2)
        with col_a:
            with st.expander(f'Blocked claims ({len(result["blocked"])})', expanded=bool(result["blocked"])):
                if result["blocked"]:
                    st.table(result["blocked"])
                else:
                    st.caption("Zero claims blocked by code or model gates.")
        with col_b:
            with st.expander("Agent trace & latency"):
                for step in result["trace"]:
                    st.write(f"**{step['step'].upper()}** · {step['ms']} ms — " + ", ".join(
                        f"{k}={v}" for k, v in step.items() if k not in ("step", "ms")
                    ))

        with st.expander("Evaluation scores"):
            ev = result.get("evaluation") or {}
            if ev.get("status") == "scored" and ev.get("metrics"):
                cols = st.columns(len(ev["metrics"]))
                for col, (name, info) in zip(cols, ev["metrics"].items()):
                    col.metric(name.replace("_", " ").title(), f'{info["score"]:.2f}', "Pass" if info["passed"] else "Fail")
            elif "lexical_overlap_estimate" in ev:
                st.metric("Lexical overlap estimate (fallback)", f'{ev["lexical_overlap_estimate"]:.2f}')
            st.json(ev)

with eval_studio:
    render_evaluation_studio(API, _cfg("API_TOKEN", ""), active_doc_ids=[options[n] for n in chosen])

with guard_lab:
    st.markdown("#### Deterministic Verification Gate Tester (Layer 1)")
    st.caption(
        "Test how TrustRAG Pro catches fabricated quotes and altered numbers before a claim ever reaches the user."
    )
    p1, p2, p3 = st.columns(3)
    default_src = "Each full-time employee receives 12 days of casual leave per calendar year, credited on January 1."
    if p1.button("Preset: Valid claim", use_container_width=True):
        st.session_state.g_src = default_src
        st.session_state.g_quote = "Each full-time employee receives 12 days of casual leave per calendar year"
        st.session_state.g_claim = "Employees get 12 days of casual leave per calendar year."
    if p2.button("Preset: Hallucinated number (30 vs 12)", use_container_width=True):
        st.session_state.g_src = default_src
        st.session_state.g_quote = "Each full-time employee receives 12 days of casual leave per calendar year"
        st.session_state.g_claim = "Employees get 30 days of casual leave per calendar year."
    if p3.button("Preset: Unverified quote", use_container_width=True):
        st.session_state.g_src = default_src
        st.session_state.g_quote = "Employees receive unlimited casual leave."
        st.session_state.g_claim = "Employees receive unlimited casual leave."

    g_src = st.text_area("Retrieved source passage", value=st.session_state.get("g_src", default_src), height=80)
    g_quote = st.text_input("Cited quote", value=st.session_state.get("g_quote", default_src))
    g_claim = st.text_input("Drafted claim", value=st.session_state.get("g_claim", "Employees get 12 days of casual leave per calendar year."))
    if st.button("Run Layer 1 Gate", type="primary"):
        verdict = call("POST", "/guard/check", json={"claim": g_claim, "quote": g_quote, "source_text": g_src})
        if verdict:
            if verdict["passed"]:
                st.success(f"PASSED — {verdict['reason']}")
            else:
                st.error(f"BLOCKED — {verdict['reason']}")

with review:
    runs = [r for r in call("GET", "/runs") or [] if r["citations"]]
    if not runs:
        st.info("Verified runs appear here for human sign-off before exporting.")
    else:
        run = st.selectbox("Select run to review", runs, format_func=lambda r: f'{r["question"][:80]} ({r["id"][:6]})')
        report_lines = [f"# Verified Research Report\n\n**Question:** {run['question']}\n"]
        for i, c in enumerate(run["citations"]):
            state = run["reviews"].get(str(i))
            status_text = {True: "Approved", False: "Rejected", None: "Pending review"}[state]
            st.markdown(f"**Claim {i + 1}** · `{status_text}`")
            st.write(c["claim"])
            st.caption(f'Quote: "{c["quote"]}" — {c["document"]}, page {c["page"]}')
            yes, no, _ = st.columns([1, 1, 6])
            if yes.button("Approve", key=f'{run["id"]}-{i}-yes', use_container_width=True):
                call("POST", f'/runs/{run["id"]}/reviews', json={"claim": i, "approved": True})
                st.rerun()
            if no.button("Reject", key=f'{run["id"]}-{i}-no', use_container_width=True):
                call("POST", f'/runs/{run["id"]}/reviews', json={"claim": i, "approved": False})
                st.rerun()
            if state is True:
                report_lines.append(f'- {c["claim"]}\n  > "{c["quote"]}" ({c["document"]}, page {c["page"]})')
            st.divider()
        if len(report_lines) > 1:
            st.download_button("Download approved report.md", "\n".join(report_lines), "report.md")

with reliability:
    stats = call("GET", "/stats")
    if stats:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Total Runs", stats["runs"])
        m2.metric("Verified", stats["answered"])
        m3.metric("Abstained", stats["abstained"])
        m4.metric("Human Approved", stats["human_approved"])
        st.bar_chart(
            {
                k.replace("_", " ").title(): [stats[k]]
                for k in ["blocked_by_code", "blocked_by_model", "human_approved", "human_rejected"]
            },
            stack=False,
        )

    st.divider()
    st.subheader("Local & Cloud Setup")
    st.code(
        "# 1. Clone & install (Python 3.11 or 3.12)\n"
        "git clone https://github.com/pushpakrai/TrustRAG.git\n"
        "cd TrustRAG\n"
        "python -m venv .venv && .venv\\Scripts\\activate\n"
        "pip install -r requirements.txt\n"
        "copy .env.example .env   # add GEMINI_API_KEY\n\n"
        "# 2. Run FastAPI + Streamlit\n"
        "uvicorn backend.main:app --port 8000\n"
        "streamlit run frontend/app.py\n\n"
        "# 3. Run tests & live evaluation\n"
        "python -m pytest tests -q\n"
        "python -m scripts.evaluate",
        language="bash",
    )
