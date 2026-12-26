"""Run the live agent on a small labelled set and write eval_results.md."""
import time
from pathlib import Path
from backend import agent, retrieval
from backend.llm import Gemini

TESTS = [  # (question, text the answer must contain; None means it must abstain)
    ("How many days of casual leave does an employee get?", "12"),
    ("How early must planned leave be requested?", "7"),
    ("When is a medical certificate needed for sick leave?", "3"),
    ("How much earned leave can be carried forward?", "30"),
    ("How many weeks of maternity leave are allowed?", None),
    ("What is the work from home allowance?", None),
]
llm = Gemini()
doc = retrieval.ingest("sample_policy.txt", Path("sample_policy.txt").read_bytes(), llm)["document_id"]
rows, passed = ["| Question | Expected | Result | Blocked | Seconds |", "|---|---|---|---|---|"], 0
for question, expected in TESTS:
    start = time.time()
    r = agent.ask(question, [doc], llm)
    claims = " ".join(c["claim"] for c in r["citations"])
    ok = not r["citations"] if expected is None else expected in claims
    passed += ok
    rows.append(f"| {question} | {expected or 'abstain'} | {'pass' if ok else 'FAIL'} "
                f"| {len(r['blocked'])} | {time.time() - start:.1f} |")
report = "\n".join(rows) + f"\n\nPassed {passed} of {len(TESTS)} with {llm.model}\n"
Path("eval_results.md").write_text(report)
print(report)
