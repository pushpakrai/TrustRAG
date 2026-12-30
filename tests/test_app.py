"""API tests with a fake Gemini and a real SQLite + Chroma store. No API key needed."""
import os, tempfile
os.environ.update(DATA_DIR=tempfile.mkdtemp(), DATABASE_URL=os.getenv("TEST_DATABASE_URL", ""), API_TOKEN="", FI_API_KEY="", FI_SECRET_KEY="")
import pytest
from fastapi.testclient import TestClient
from backend import main
from backend.agent import gate

FACT = "Staff get 12 days of casual leave per year."

class FakeGemini:
    def embed(self, texts):
        return [[1.0, len(t) % 7 / 10, 0.5] for t in texts]

    def json(self, prompt):
        if "search queries" in prompt or "found no proof" in prompt:
            return {"queries": ["casual leave"]}
        if '"verdicts"' in prompt:
            return {"verdicts": [{"id": 0, "supported": True}]}
        if "maternity" in prompt:
            return {"claims": []}
        claim = FACT.replace("12", "30") if "bonus" in prompt else FACT
        return {"claims": [{"claim": claim, "quote": FACT, "passage": 0}]}

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "Gemini", FakeGemini)
    client = TestClient(main.app)
    client.post("/documents", files={"file": ("policy.txt", FACT.encode())})
    return client

def test_answer_review_and_stats(client):
    body = client.post("/ask", json={"question": "How much casual leave?"}).json()
    assert body["status"] == "verified" and body["citations"][0]["page"] == 1
    assert body["trace"][1]["mode"] == "hybrid"
    saved = client.post(f"/runs/{body['id']}/reviews", json={"claim": 0, "approved": True})
    assert saved.status_code == 200
    assert client.get("/runs").json()[0]["reviews"] == {"0": True}
    assert client.get("/stats").json()["human_approved"] == 1

def test_abstains_after_rewriting_the_search(client):
    body = client.post("/ask", json={"question": "What is the maternity leave?"}).json()
    assert body["status"] == "abstained"
    assert "rewrite" in [s["step"] for s in body["trace"]]

def test_invented_number_is_blocked(client):
    body = client.post("/ask", json={"question": "Is there a bonus leave?"}).json()
    assert body["status"] == "abstained" and body["blocked"][0]["layer"] == "code"

def test_delete_duplicate_and_limits(client):
    again = client.post("/documents", files={"file": ("policy.txt", FACT.encode())}).json()
    assert again["duplicate"]
    assert client.delete(f"/documents/{again['document_id']}").status_code == 200
    assert client.get("/documents").json() == []
    big = client.post("/documents", files={"file": ("big.txt", b"a" * 10_000_001)})
    assert big.status_code == 413

def test_token_is_enforced(client, monkeypatch):
    monkeypatch.setenv("API_TOKEN", "secret")
    assert client.get("/health").status_code == 200
    assert client.get("/documents").status_code == 401
    assert client.get("/documents", headers={"X-API-Token": "secret"}).status_code == 200

def test_gate_blocks_bad_sources():
    assert gate(FACT, FACT, None)
    assert gate(FACT, "a quote that is not there", {"text": FACT})
    assert gate(FACT, "short", {"text": "short"})
    assert gate(FACT.replace("12", "30"), FACT, {"text": FACT})
    assert gate(FACT, FACT, {"text": FACT}) is None

def test_model_layer_blocks_unsupported_claim(client, monkeypatch):
    class RejectingGemini(FakeGemini):
        def json(self, prompt):
            if '"verdicts"' in prompt:
                return {"verdicts": [{"id": 0, "supported": False, "reason": "not implied"}]}
            return super().json(prompt)

    monkeypatch.setattr(main, "Gemini", RejectingGemini)
    body = client.post("/ask", json={"question": "How much casual leave?"}).json()
    assert body["status"] == "abstained"
    assert any(b["layer"] == "model" and b["reason"] == "not implied" for b in body["blocked"])

def test_json_parser_strips_markdown_fences():
    from backend.llm import _parse_json
    assert _parse_json('```json\n{"ok": true}\n```') == {"ok": True}
    with pytest.raises(ValueError):
        _parse_json("[1, 2, 3]")

def test_root_and_guard_check_endpoint(client):
    root = client.get("/")
    assert root.status_code == 200 and root.json()["service"] == "TrustRAG Pro"
    bad = client.post("/guard/check", json={
        "claim": "Employees get 30 days of casual leave.",
        "quote": "Employees receive 12 days of casual leave.",
        "source_text": "Employees receive 12 days of casual leave.",
    }).json()
    assert not bad["passed"] and "30" in bad["reason"]
    good = client.post("/guard/check", json={
        "claim": "Employees get 12 days of casual leave.",
        "quote": "Employees receive 12 days of casual leave.",
        "source_text": "Employees receive 12 days of casual leave.",
    }).json()
    assert good["passed"]


def test_evaluation_studio_runs_compare_and_auth(client, tmp_path, monkeypatch):
    monkeypatch.setenv("EVAL_DB_PATH", str(tmp_path / "eval_test.sqlite3"))
    client.post("/documents", files={"file": ("policy.txt", b"Each employee gets 12 days of casual leave.", "text/plain")})

    batch = {
        "dataset": "northwind-test",
        "cases": [
            {
                "id": "c1",
                "question": "How many days of casual leave?",
                "expected_abstain": False,
                "expected_terms": ["12"],
                "require_citation": True,
            },
            {
                "id": "c2",
                "question": "What is the sabbatical budget?",
                "expected_abstain": False,
                "expected_terms": ["999"],
                "require_citation": True,
            },
        ],
    }

    r1 = client.post("/evaluations/runs", json=batch)
    assert r1.status_code == 200
    s1 = r1.json()["summary"]
    assert s1["total"] == 2 and s1["passed"] == 1 and s1["failed"] == 1 and s1["errors"] == 0

    runs = client.get("/evaluations/runs").json()
    assert len(runs) == 1
    detail = client.get(f"/evaluations/runs/{r1.json()['id']}").json()
    assert len(detail["cases"]) == 2
    assert {c["case_id"]: c["status"] for c in detail["cases"]} == {"c1": "passed", "c2": "failed"}

    # Second run where c2 is now expected_terms=["12"]? Wait: comparison rejects changed expectations!
    # Instead, let's test compare with identical expectations on a second run.
    r2 = client.post("/evaluations/runs", json=batch)
    assert r2.status_code == 200
    cmp = client.get("/evaluations/compare", params={"base": r1.json()["id"], "current": r2.json()["id"]}).json()
    assert cmp["shared_cases"] == 2 and cmp["pass_rate_delta"] == 0.0

    # Enforce API_TOKEN on evaluation routes
    monkeypatch.setenv("API_TOKEN", "secret-token")
    assert client.get("/evaluations/runs").status_code == 401
    assert client.get("/evaluations/runs", headers={"X-API-Token": "secret-token"}).status_code == 200


def test_human_review_persistence_and_invalid_claims(client):
    client.post("/documents", files={"file": ("policy.txt", b"Each employee gets 12 days of casual leave.", "text/plain")})
    run = client.post("/ask", json={"question": "How much casual leave?"}).json()
    run_id = run["id"]

    # Approve and confirm persistence via GET /runs
    assert client.post(f"/runs/{run_id}/reviews", json={"claim": 0, "approved": True, "note": "verified"}).status_code == 200
    stored = next(r for r in client.get("/runs").json() if r["id"] == run_id)
    assert stored["reviews"].get("0") is True or stored["reviews"].get(0) is True

    # Update to Reject and confirm no duplicate review rows
    assert client.post(f"/runs/{run_id}/reviews", json={"claim": 0, "approved": False, "note": "revoked"}).status_code == 200
    stored_after = next(r for r in client.get("/runs").json() if r["id"] == run_id)
    assert stored_after["reviews"].get("0") is False or stored_after["reviews"].get(0) is False

    # Invalid claim indices and nonexistent run ID
    assert client.post(f"/runs/{run_id}/reviews", json={"claim": 99, "approved": True}).status_code == 404
    assert client.post(f"/runs/{run_id}/reviews", json={"claim": -1, "approved": True}).status_code == 422
    assert client.post("/runs/nonexistent-id/reviews", json={"claim": 0, "approved": True}).status_code == 404


def test_evaluation_comparison_regressions_and_validation(client, tmp_path, monkeypatch):
    from evaluation import router as eval_router

    monkeypatch.setenv("EVAL_DB_PATH", str(tmp_path / "eval_cmp.sqlite3"))
    cases = [
        {"id": f"case-{i}", "question": f"Q{i}", "expected_abstain": False, "expected_terms": ["ok"], "require_citation": True}
        for i in range(1, 9)
    ]
    # Baseline: 6 pass (1-6), 2 fail (7-8) -> 75.0%
    baseline_answers = {f"Q{i}": ("ok" if i <= 6 else "wrong") for i in range(1, 9)}
    # Current: 7 pass (1-5, 7-8), 1 fail (6) -> 87.5% (2 improved: 7,8; 1 regressed: 6; 5 unchanged: 1-5)
    current_answers = {f"Q{i}": ("ok" if i != 6 else "wrong") for i in range(1, 9)}

    try:
        eval_router.configure_runner(
            lambda q, _=None: {"answer": baseline_answers[q], "abstained": False, "citations": [{"claim": "ok"}]}
        )
        r_base = client.post("/evaluations/runs", json={"dataset": "matrix-v1", "cases": cases}).json()
        assert r_base["summary"]["passed"] == 6 and r_base["summary"]["failed"] == 2

        eval_router.configure_runner(
            lambda q, _=None: {"answer": current_answers[q], "abstained": False, "citations": [{"claim": "ok"}]}
        )
        r_curr = client.post("/evaluations/runs", json={"dataset": "matrix-v1", "cases": cases}).json()
        assert r_curr["summary"]["passed"] == 7 and r_curr["summary"]["failed"] == 1

        cmp = client.get("/evaluations/compare", params={"base": r_base["id"], "current": r_curr["id"]}).json()
        assert cmp["base_pass_rate"] == 0.75 and cmp["current_pass_rate"] == 0.875
        assert cmp["pass_rate_delta"] == 0.125
        assert cmp["improvements"] == ["case-7", "case-8"]
        assert cmp["regressions"] == ["case-6"]
        assert len(cmp["unchanged"]) == 5

        # Incompatible dataset and changed expectations are rejected with 422
        r_other = client.post("/evaluations/runs", json={"dataset": "other-ds", "cases": cases[:1]}).json()
        assert client.get("/evaluations/compare", params={"base": r_base["id"], "current": r_other["id"]}).status_code == 422
        changed = [{**cases[0], "expected_terms": ["different"]}]
        r_changed = client.post("/evaluations/runs", json={"dataset": "matrix-v1", "cases": changed}).json()
        assert client.get("/evaluations/compare", params={"base": r_base["id"], "current": r_changed["id"]}).status_code == 422

        # Runner exceptions are counted as errors, never passed
        def failing_runner(_q, _=None):
            raise RuntimeError("boom")

        eval_router.configure_runner(failing_runner)
        r_err = client.post("/evaluations/runs", json={"dataset": "matrix-v1", "cases": cases[:1]}).json()
        assert r_err["summary"]["errors"] == 1 and r_err["summary"]["passed"] == 0
    finally:
        eval_router.configure_runner(main._evaluation_adapter)


def test_csv_and_markdown_exports():
    import csv
    import io
    from evaluation.exports import build_evaluation_csv, build_markdown_report

    csv_text = build_evaluation_csv(
        "run-123",
        "northwind-v1",
        [
            {
                "case_id": "c1",
                "question": 'Casual leave, "quote", and\nnewline — ₹100',
                "expected": {"expected_abstain": False, "expected_terms": ["12"]},
                "status": "passed",
                "reason": "Verified",
                "observed": {"answer": "=1+1"},
            },
            {
                "case_id": "c2",
                "question": "@SUM(A1:A2)",
                "expected": {"expected_abstain": True},
                "status": "failed",
                "reason": "-bad",
                "observed": {"answer": "+cmd"},
            },
        ],
    )
    rows = list(csv.DictReader(io.StringIO(csv_text)))
    assert len(rows) == 2
    assert rows[0]["Run ID"] == "run-123" and rows[0]["Result"] == "PASSED"
    assert rows[0]["Observed Answer"] == "'=1+1"
    assert rows[1]["Evaluation Question"] == "'@SUM(A1:A2)" and rows[1]["Reason"] == "'-bad"
    assert rows[1]["Observed Answer"] == "'+cmd"

    run_data = {
        "id": "run-abc",
        "question": "What are the leave rules?",
        "citations": [
            {"claim": "12 days casual leave", "quote": "receives 12 days", "document": "policy.txt", "page": 1},
            {"claim": "Rejected claim", "quote": "bad quote", "document": "policy.txt", "page": 2},
            {"claim": "Pending claim", "quote": "pending quote", "document": "policy.txt", "page": 3},
        ],
        "reviews": {"0": True, "1": False},
    }
    md = build_markdown_report(run_data)
    assert md is not None
    assert "run-abc" in md
    assert "12 days casual leave" in md and "policy.txt, page 1" in md
    assert "Rejected claim" not in md and "Pending claim" not in md
    assert build_markdown_report({**run_data, "reviews": {"0": False}}) is None


def test_health_and_guard_lab_matrix(client):
    health = client.get("/health")
    assert health.status_code == 200 and health.json()["ok"] is True

    bad_quote = client.post("/guard/check", json={
        "claim": "Employees get unlimited leave.",
        "quote": "Employees receive unlimited casual leave.",
        "source_text": "Each employee receives 12 days of casual leave.",
    }).json()
    assert not bad_quote["passed"]
