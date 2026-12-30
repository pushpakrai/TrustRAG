import csv
import io
import json
import requests
import streamlit as st

DEFAULT_TEST_SET = {
    "dataset": "northwind-v1",
    "cases": [
        {
            "id": "leave-01",
            "question": "How many days of casual leave does an employee get per calendar year?",
            "expected_abstain": False,
            "expected_terms": ["12"],
            "require_citation": True,
        },
        {
            "id": "leave-02",
            "question": "Can unused casual leave be carried forward?",
            "expected_abstain": False,
            "expected_terms": ["cannot", "carried forward"],
            "require_citation": True,
        },
        {
            "id": "leave-03",
            "question": "How many days in advance must planned leave be requested?",
            "expected_abstain": False,
            "expected_terms": ["7"],
            "require_citation": True,
        },
        {
            "id": "leave-04",
            "question": "When is a medical certificate required for sick leave?",
            "expected_abstain": False,
            "expected_terms": ["3"],
            "require_citation": True,
        },
        {
            "id": "leave-05",
            "question": "At what rate does earned leave accrue per month?",
            "expected_abstain": False,
            "expected_terms": ["1.5"],
            "require_citation": True,
        },
        {
            "id": "leave-06",
            "question": "What is the maximum number of earned leave days that can be carried forward?",
            "expected_abstain": False,
            "expected_terms": ["30"],
            "require_citation": True,
        },
        {
            "id": "leave-07",
            "question": "How many days of paid bereavement leave are provided?",
            "expected_abstain": False,
            "expected_terms": ["5"],
            "require_citation": True,
        },
        {
            "id": "abstain-01",
            "question": "What is the annual paternity and maternity leave allowance?",
            "expected_abstain": True,
            "expected_terms": [],
            "require_citation": False,
        },
    ],
}


def _headers(api_token: str = "") -> dict[str, str]:
    return {"X-API-Token": api_token} if api_token else {}


def _run_batch(api_url: str, headers: dict[str, str], payload: dict) -> dict | None:
    try:
        resp = requests.post(
            f"{api_url.rstrip('/')}/evaluations/runs",
            json=payload,
            headers=headers,
            timeout=180,
        )
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException as exc:
        st.error(f"Evaluation run failed: {exc}")
        return None


def _expected_label(exp: dict) -> str:
    if exp.get("expected_abstain"):
        return "Abstain (out of scope)"
    terms = exp.get("expected_terms") or []
    return ", ".join(terms) if terms else "Cited answer"


def _status_badge(status: str) -> str:
    if status == "passed":
        return "Passed"
    if status == "error":
        return "Error"
    return "Failed"


def render_evaluation_studio(
    api_url: str,
    api_token: str = "",
    active_doc_ids: list[str] | None = None,
):
    headers = _headers(api_token)
    base_url = api_url.rstrip("/")

    h_left, h_right = st.columns([4, 1.4])
    with h_left:
        st.subheader("Evaluation Studio")
        st.caption("Test, measure and compare TrustRAG's reliability over time.")
    with h_right:
        if st.button("Run evaluation", type="primary", use_container_width=True, key="eval_run_btn"):
            payload = {**DEFAULT_TEST_SET}
            if active_doc_ids:
                payload["doc_ids"] = active_doc_ids
            with st.spinner("Running real evaluation batch against TrustRAG agent..."):
                created = _run_batch(base_url, headers, payload)
            if created:
                st.success(
                    f"Completed run {created['id'][:8]} — "
                    f"{created['summary']['passed']}/{created['summary']['total']} passed"
                )
                st.rerun()

    try:
        r = requests.get(f"{base_url}/evaluations/runs", headers=headers, timeout=25)
        r.raise_for_status()
        runs = r.json()
    except requests.RequestException as exc:
        st.error(f"Evaluation service unavailable: {exc}")
        return

    sub_overview, sub_sets, sub_history, sub_compare = st.tabs(
        ["Overview", "Test Sets", "Run History", "Compare Runs"]
    )

    with sub_sets:
        st.caption("Run the built-in `northwind-v1` suite or edit JSON cases below.")
        raw_json = st.text_area(
            "Batch payload (JSON)",
            value=json.dumps(DEFAULT_TEST_SET, indent=2),
            height=300,
            key="eval_custom_json",
        )
        if st.button("Run custom batch", key="eval_custom_btn"):
            try:
                parsed = json.loads(raw_json)
                if active_doc_ids and "doc_ids" not in parsed:
                    parsed["doc_ids"] = active_doc_ids
            except json.JSONDecodeError as exc:
                st.error(f"Invalid JSON: {exc}")
                parsed = None
            if parsed:
                with st.spinner("Running custom evaluation batch..."):
                    created = _run_batch(base_url, headers, parsed)
                if created:
                    st.success(
                        f"Completed run {created['id'][:8]} — "
                        f"{created['summary']['passed']}/{created['summary']['total']} passed"
                    )
                    st.rerun()

    if not runs:
        with sub_overview:
            st.info(
                "No evaluation runs recorded yet. Make sure `sample_policy.txt` is indexed, "
                "then click **Run evaluation** above to record your first real baseline."
            )
        with sub_history:
            st.info("No evaluation runs recorded yet.")
        with sub_compare:
            st.info("Run at least two evaluations on the same dataset to compare them.")
        return

    labels = {
        r["id"]: f"{r['dataset']} · {r['id'][:8]} · {r['summary']['pass_rate']:.1%} ({r['created_at'][:19]})"
        for r in runs
    }
    ids = list(labels)

    with sub_overview:
        chosen = st.selectbox("Selected run", ids, format_func=lambda x: labels[x], key="eval_selected_run")
        try:
            detail = requests.get(f"{base_url}/evaluations/runs/{chosen}", headers=headers, timeout=25)
            detail.raise_for_status()
            data = detail.json()
        except requests.RequestException as exc:
            st.error(f"Failed to load run details: {exc}")
            return

        s = data["summary"]
        total = max(1, s["total"])
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Passed", f"{s['passed']}/{s['total']}", f"{s['passed'] / total:.1%}")
        c2.metric("Failed", s["failed"], f"{s['failed'] / total:.1%}")
        c3.metric("Error", s["errors"], f"{s['errors'] / total:.1%}")
        c4.metric("Total Tests", s["total"], f"{s.get('duration_s', 0)}s")

        chart_col, meta_col = st.columns([2, 1])
        with chart_col:
            st.markdown("**Accuracy Over Time**")
            ordered = list(reversed(runs))
            chart_rows = [
                {"Run": f"#{i + 1} ({x['id'][:6]})", "Pass Rate (%)": round(x["summary"]["pass_rate"] * 100, 1)}
                for i, x in enumerate(ordered)
            ]
            st.line_chart(chart_rows, x="Run", y="Pass Rate (%)", height=220)
        with meta_col:
            st.markdown("**Run Details**")
            st.markdown(
                f"- **Run ID:** `{data['id'][:8]}`\n"
                f"- **Dataset:** `{data['dataset']}`\n"
                f"- **Created:** `{data['created_at'][:19].replace('T', ' ')} UTC`\n"
                f"- **Pass Rate:** `{s['pass_rate']:.1%}`\n"
                f"- **Duration:** `{s.get('duration_s', '—')} s`"
            )

        st.markdown(f"**Test Results — Run `{data['id'][:8]}`**")
        records = [
            {
                "#": idx + 1,
                "Case ID": x["case_id"],
                "Evaluation Question": x["question"],
                "Expected Outcome": _expected_label(x["expected"]),
                "Result": _status_badge(x.get("status", "passed" if x["passed"] else "failed")),
                "Reason": x.get("reason", ""),
                "Observed Answer": x["observed"].get("answer", ""),
            }
            for idx, x in enumerate(data["cases"])
        ]
        st.dataframe(records, use_container_width=True, hide_index=True)

        if records:
            output = io.StringIO()
            writer = csv.DictWriter(output, fieldnames=list(records[0].keys()))
            writer.writeheader()
            writer.writerows(records)
            st.download_button(
                "Export CSV",
                output.getvalue(),
                file_name=f"evaluation_{data['id'][:8]}.csv",
                mime="text/csv",
                key="eval_export_csv",
            )

    with sub_history:
        history_rows = [
            {
                "Run ID": r["id"][:8],
                "Dataset": r["dataset"],
                "Created (UTC)": r["created_at"][:19].replace("T", " "),
                "Passed": f"{r['summary']['passed']}/{r['summary']['total']}",
                "Failed": r["summary"]["failed"],
                "Errors": r["summary"]["errors"],
                "Pass Rate": f"{r['summary']['pass_rate']:.1%}",
                "Duration (s)": r["summary"].get("duration_s", "—"),
            }
            for r in runs
        ]
        st.dataframe(history_rows, use_container_width=True, hide_index=True)

    with sub_compare:
        same_dataset = [r for r in runs if r["dataset"] == runs[0]["dataset"]]
        if len(same_dataset) < 2:
            st.info("Need at least two runs on the same dataset to compare.")
        else:
            col_b, col_c = st.columns(2)
            with col_b:
                base_id = st.selectbox(
                    "Baseline",
                    [r["id"] for r in same_dataset],
                    index=1,
                    format_func=lambda x: labels[x],
                    key="eval_cmp_base",
                )
            with col_c:
                curr_id = st.selectbox(
                    "Current",
                    [r["id"] for r in same_dataset],
                    index=0,
                    format_func=lambda x: labels[x],
                    key="eval_cmp_curr",
                )
            if st.button("Compare", type="primary", key="eval_cmp_btn"):
                if base_id == curr_id:
                    st.warning("Choose two different runs to compare.")
                else:
                    try:
                        res = requests.get(
                            f"{base_url}/evaluations/compare",
                            params={"base": base_id, "current": curr_id},
                            headers=headers,
                            timeout=25,
                        )
                        res.raise_for_status()
                        cmp = res.json()
                        m1, m2, m3, m4 = st.columns(4)
                        m1.metric("Accuracy Delta", f"{cmp['pass_rate_delta']:+.1%}")
                        m2.metric("Improved", len(cmp["improvements"]))
                        m3.metric("Regressed", len(cmp["regressions"]))
                        m4.metric("Unchanged", len(cmp.get("unchanged", [])))
                        if cmp.get("warning"):
                            st.warning(cmp["warning"])
                        if cmp["improvements"]:
                            st.success(f"Improved cases: {', '.join(cmp['improvements'])}")
                        if cmp["regressions"]:
                            st.error(f"Regressed cases: {', '.join(cmp['regressions'])}")
                    except requests.RequestException as exc:
                        st.error(f"Comparison failed: {exc}")
