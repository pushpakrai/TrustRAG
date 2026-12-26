import os
import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()
API = os.getenv("API_URL", "http://localhost:8000")
HEADERS = {"X-API-Token": os.getenv("API_TOKEN", "")}

def call(method, route, **kwargs):
    try:
        reply = requests.request(method, API + route, headers=HEADERS, timeout=300, **kwargs)
        if reply.ok:
            return reply.json()
        st.error(reply.json().get("detail", reply.text))
    except (requests.RequestException, ValueError):
        st.error("Backend is not reachable. Start it with: uvicorn backend.main:app")

st.set_page_config(page_title="TrustRAG Pro", layout="wide")
st.title("TrustRAG Pro")
st.caption("A research agent that answers only what it can prove from your documents.")

with st.sidebar:
    st.header("Documents")
    files = st.file_uploader("PDF, TXT or MD", type=["pdf", "txt", "md"], accept_multiple_files=True)
    if st.button("Index documents"):
        for f in files or []:
            with st.spinner(f"Indexing {f.name}"):
                if call("POST", "/documents", files={"file": (f.name, f.getvalue())}):
                    st.success(f"Indexed {f.name}")
    documents = call("GET", "/documents") or []
    options = {f'{d["name"]} ({d["id"][:6]})': d["id"] for d in documents}
    chosen = st.multiselect("Search in", list(options), default=list(options))
    if chosen and st.button("Delete selected"):
        for name in chosen:
            call("DELETE", f"/documents/{options[name]}")
        st.rerun()

research, review, reliability = st.tabs(["Research", "Human review", "Reliability"])

with research:
    question = st.text_area("Your question")
    if st.button("Research and verify", type="primary") and question.strip():
        if not chosen:
            st.warning("Index and select a document first.")
        else:
            with st.spinner("Planning, retrieving and checking"):
                st.session_state.result = call(
                    "POST", "/ask", json={"question": question, "document_ids": [options[n] for n in chosen]})
    result = st.session_state.get("result")
    if result:
        (st.success if result["status"] == "verified" else st.warning)(result["answer"])
        for c in result["citations"]:
            with st.expander(f'{c["document"]}, page {c["page"]}: {c["claim"]}'):
                st.code(c["quote"], language=None, wrap_lines=True)
        st.subheader(f'Blocked claims: {len(result["blocked"])}')
        if result["blocked"]:
            st.table(result["blocked"])
        with st.expander("Agent steps"):
            st.json(result["trace"])
        with st.expander("Future AGI local evaluation"):
            st.json(result["evaluation"])

with review:
    runs = [r for r in call("GET", "/runs") or [] if r["citations"]]
    if not runs:
        st.info("Answered questions appear here for approval.")
    else:
        run = st.selectbox("Answer to review", runs, format_func=lambda r: f'{r["question"][:80]} ({r["id"][:6]})')
        report = []
        for i, c in enumerate(run["citations"]):
            state = run["reviews"].get(str(i))
            st.write(c["claim"])
            st.caption(f'"{c["quote"]}" | {c["document"]}, page {c["page"]}')
            yes, no, label = st.columns([1, 1, 6])
            for column, text, approved in ((yes, "Approve", True), (no, "Reject", False)):
                if column.button(text, key=f'{run["id"]}-{i}-{approved}'):
                    call("POST", f'/runs/{run["id"]}/reviews', json={"claim": i, "approved": approved})
                    st.rerun()
            label.write({True: "Approved", False: "Rejected", None: "Not reviewed"}[state])
            if state:
                report.append(f'- {c["claim"]}\n  Source: {c["document"]}, page {c["page"]}: "{c["quote"]}"')
        if report:
            st.download_button("Download approved report", "\n".join(report), "report.md")

with reliability:
    stats = call("GET", "/stats")
    if stats:
        for column, key in zip(st.columns(3), ["runs", "answered", "abstained"]):
            column.metric(key.capitalize(), stats[key])
        st.bar_chart({k.replace("_", " "): [stats[k]] for k in
                      ["blocked_by_code", "blocked_by_model", "human_approved", "human_rejected"]}, stack=False)
