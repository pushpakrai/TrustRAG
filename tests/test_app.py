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
