"""Export helpers for Evaluation Studio CSV and Human Review Markdown reports."""

import csv
import io

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe_csv_cell(value: object) -> str:
    text = "" if value is None else str(value)
    if text.startswith(FORMULA_PREFIXES):
        return f"'{text}"
    return text


def expected_outcome_label(exp: dict) -> str:
    if exp.get("expected_abstain"):
        return "Abstain (out of scope)"
    terms = exp.get("expected_terms") or []
    return ", ".join(terms) if terms else "Cited answer"


def build_evaluation_csv(run_id: str, dataset: str, cases: list[dict]) -> str:
    """Serialize evaluation run cases to CSV with formula-injection protection."""
    output = io.StringIO()
    fieldnames = [
        "Run ID",
        "Dataset",
        "Case ID",
        "Evaluation Question",
        "Expected Outcome",
        "Result",
        "Reason",
        "Observed Answer",
    ]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    for case in cases:
        status = case.get("status") or ("passed" if case.get("passed") else "failed")
        writer.writerow({
            "Run ID": _safe_csv_cell(run_id),
            "Dataset": _safe_csv_cell(dataset),
            "Case ID": _safe_csv_cell(case.get("case_id", "")),
            "Evaluation Question": _safe_csv_cell(case.get("question", "")),
            "Expected Outcome": _safe_csv_cell(expected_outcome_label(case.get("expected") or {})),
            "Result": status.upper(),
            "Reason": _safe_csv_cell(case.get("reason") or case.get("error") or ""),
            "Observed Answer": _safe_csv_cell((case.get("observed") or {}).get("answer", "")),
        })
    return output.getvalue()


def build_markdown_report(run: dict) -> str | None:
    """Build a Markdown report containing only human-approved claims and citations."""
    reviews = run.get("reviews") or {}
    approved_lines = []
    for idx, citation in enumerate(run.get("citations") or []):
        decision = reviews.get(str(idx), reviews.get(idx))
        if decision is True:
            approved_lines.append(
                f'- {citation["claim"]}\n  > "{citation["quote"]}" ({citation["document"]}, page {citation["page"]})'
            )
    if not approved_lines:
        return None
    header = (
        f"# Verified Research Report\n\n"
        f"**Run ID:** `{run.get('id', 'unknown')}`  \n"
        f"**Question:** {run.get('question', '')}\n"
    )
    return "\n".join([header, *approved_lines]) + "\n"
