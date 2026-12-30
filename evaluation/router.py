import datetime
import json
import os
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Callable

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/evaluations", tags=["Evaluation Studio"])
DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "evaluation_history.sqlite3"
_runner: Callable | None = None


def configure_runner(fn: Callable):
    """Configure fn(question: str, doc_ids: list[str] | None = None) -> dict."""
    global _runner
    _runner = fn


def _db_path() -> str:
    return os.getenv("EVAL_DB_PATH", str(DEFAULT_DB))


def connection():
    db_file = Path(_db_path())
    db_file.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(db_file), timeout=20)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA busy_timeout=20000")
    db.execute(
        "CREATE TABLE IF NOT EXISTS eval_runs ("
        "id TEXT PRIMARY KEY, "
        "created_at TEXT NOT NULL, "
        "dataset TEXT NOT NULL, "
        "status TEXT NOT NULL, "
        "summary TEXT NOT NULL)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS eval_cases ("
        "run_id TEXT NOT NULL, "
        "case_id TEXT NOT NULL, "
        "question TEXT NOT NULL, "
        "expected TEXT NOT NULL, "
        "observed TEXT NOT NULL, "
        "passed INTEGER NOT NULL, "
        "error TEXT, "
        "PRIMARY KEY(run_id, case_id))"
    )
    db.commit()
    return db


class Case(BaseModel):
    id: str = Field(min_length=1)
    question: str = Field(min_length=1)
    expected_abstain: bool = False
    expected_terms: list[str] = Field(default_factory=list)
    require_citation: bool = True


class Batch(BaseModel):
    dataset: str = Field(min_length=1)
    doc_ids: list[str] | None = None
    cases: list[Case] = Field(min_length=1, max_length=100)


def _evaluate_case(case: Case, result: dict) -> tuple[bool, dict, str]:
    answer = str(result.get("answer") or "")
    citations = result.get("citations") or []
    abstained = bool(result.get("abstained", not citations))
    observed = {"answer": answer, "abstained": abstained, "citations": citations}

    if case.expected_abstain:
        if abstained:
            return True, observed, "Abstained as expected (insufficient evidence)"
        return False, observed, "Expected abstention, but model answered"

    if abstained:
        return False, observed, "Abstained unexpectedly when evidence was expected"

    missing = [t for t in case.expected_terms if t.casefold() not in answer.casefold()]
    if missing:
        return False, observed, f"Missing expected terms: {', '.join(missing)}"

    if case.require_citation and not citations:
        return False, observed, "Missing supporting citation"

    if case.expected_terms:
        return True, observed, f"Verified terms ({', '.join(case.expected_terms)}) with citation"
    return True, observed, "Verified with supporting citation"


@router.post("/runs")
def start_run(batch: Batch):
    if _runner is None:
        raise HTTPException(503, "Evaluation runner not configured")
    if len({c.id for c in batch.cases}) != len(batch.cases):
        raise HTTPException(422, "Duplicate case IDs")

    run_id = str(uuid.uuid4())
    t0 = time.perf_counter()
    rows = []

    for case in batch.cases:
        error = None
        observed = {}
        passed = False
        reason = ""
        try:
            try:
                result = _runner(case.question, batch.doc_ids)
            except TypeError:
                result = _runner(case.question)
            if not isinstance(result, dict):
                raise TypeError("Runner must return a dict")
            passed, observed, reason = _evaluate_case(case, result)
        except Exception as exc:
            error = f"{type(exc).__name__}: {str(exc)[:300]}"
            reason = error
        observed_payload = {**observed, "reason": reason}
        rows.append((
            run_id,
            case.id,
            case.question,
            case.model_dump_json(),
            json.dumps(observed_payload, default=str),
            int(passed),
            error,
        ))

    duration_s = round(time.perf_counter() - t0, 2)
    total = len(rows)
    passed_count = sum(r[5] for r in rows)
    errors_count = sum(bool(r[6]) for r in rows)
    failed_count = total - passed_count - errors_count
    summary = {
        "total": total,
        "passed": passed_count,
        "failed": failed_count,
        "errors": errors_count,
        "pass_rate": round(passed_count / total, 4),
        "duration_s": duration_s,
    }
    created_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
    with connection() as db:
        db.execute(
            "INSERT INTO eval_runs VALUES (?,?,?,?,?)",
            (run_id, created_at, batch.dataset, "completed", json.dumps(summary)),
        )
        db.executemany("INSERT INTO eval_cases VALUES (?,?,?,?,?,?,?)", rows)

    return {"id": run_id, "created_at": created_at, "dataset": batch.dataset, "summary": summary}


@router.get("/runs")
def history(limit: int = 20):
    with connection() as db:
        rows = db.execute(
            "SELECT * FROM eval_runs ORDER BY created_at DESC LIMIT ?",
            (max(1, min(limit, 100)),),
        ).fetchall()
    return [{**dict(r), "summary": json.loads(r["summary"])} for r in rows]


@router.get("/runs/{run_id}")
def get_run(run_id: str):
    with connection() as db:
        run = db.execute("SELECT * FROM eval_runs WHERE id=?", (run_id,)).fetchone()
        cases = db.execute(
            "SELECT * FROM eval_cases WHERE run_id=? ORDER BY case_id",
            (run_id,),
        ).fetchall()
    if not run:
        raise HTTPException(404, "Run not found")
    formatted_cases = []
    for c in cases:
        obs = json.loads(c["observed"])
        err = c["error"]
        passed = bool(c["passed"])
        status = "error" if err else ("passed" if passed else "failed")
        formatted_cases.append({
            **dict(c),
            "expected": json.loads(c["expected"]),
            "observed": obs,
            "passed": passed,
            "status": status,
            "reason": obs.get("reason") or err or ("Passed" if passed else "Failed"),
        })
    return {
        **dict(run),
        "summary": json.loads(run["summary"]),
        "cases": formatted_cases,
    }


@router.get("/compare")
def compare(base: str, current: str):
    a = get_run(base)
    b = get_run(current)
    if a["dataset"] != b["dataset"]:
        raise HTTPException(422, "Runs must use the same dataset")
    amap = {c["case_id"]: c for c in a["cases"]}
    bmap = {c["case_id"]: c for c in b["cases"]}
    shared = sorted(set(amap) & set(bmap))
    if not shared:
        raise HTTPException(422, "No shared case IDs")
    if any(amap[k]["expected"] != bmap[k]["expected"] for k in shared):
        raise HTTPException(422, "Case expectations changed; comparison is invalid")
    regressions = [k for k in shared if amap[k]["passed"] and not bmap[k]["passed"]]
    improvements = [k for k in shared if not amap[k]["passed"] and bmap[k]["passed"]]
    unchanged = [k for k in shared if amap[k]["passed"] == bmap[k]["passed"]]
    return {
        "base": base,
        "current": current,
        "shared_cases": len(shared),
        "regressions": regressions,
        "improvements": improvements,
        "unchanged": unchanged,
        "base_pass_rate": a["summary"]["pass_rate"],
        "current_pass_rate": b["summary"]["pass_rate"],
        "pass_rate_delta": round(b["summary"]["pass_rate"] - a["summary"]["pass_rate"], 4),
        "warning": "Different case sets" if len(shared) != len(amap) or len(shared) != len(bmap) else None,
    }
