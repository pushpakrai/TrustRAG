import os
from fastapi import APIRouter, Depends, FastAPI, File, Header, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func
from . import agent, retrieval
from .db import Chunk, Document, Review, Run, db
from .llm import Gemini

def auth(x_api_token: str = Header("")):
    token = os.getenv("API_TOKEN")
    if token and x_api_token != token:
        raise HTTPException(401, "Wrong or missing API token")

app = FastAPI(title="TrustRAG Pro", version="2.0")
protected = APIRouter(dependencies=[Depends(auth)])

class Query(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    document_ids: list[str] | None = None

class Decision(BaseModel):
    claim: int = Field(ge=0)
    approved: bool
    note: str = Field("", max_length=500)

class GuardCheck(BaseModel):
    claim: str = Field(min_length=1, max_length=1000)
    quote: str = Field(max_length=2000)
    source_text: str = Field(min_length=1, max_length=5000)

def failed(error):
    return HTTPException(503, f"{type(error).__name__}: {str(error)[:300]}")

@app.get("/")
def root():
    return {"service": "TrustRAG Pro", "status": "ok", "docs": "/docs", "health": "/health"}

@app.get("/health")
def health():
    return {
        "ok": True,
        "gemini_configured": bool(os.getenv("GEMINI_API_KEY")),
        "vector_backend": retrieval.vector_backend_name(),
    }

@protected.get("/documents")
def documents():
    with db() as s:
        counts = dict(s.query(Chunk.doc_id, func.count(Chunk.id)).group_by(Chunk.doc_id).all())
        return [{"id": d.id, "name": d.name, "chunks": counts.get(d.id, 0)} for d in s.query(Document).all()]

@protected.post("/documents")
def upload(file: UploadFile = File(...)):
    raw = file.file.read(10_000_001)
    if len(raw) > 10_000_000:
        raise HTTPException(413, "File is larger than 10 MB")
    try:
        return retrieval.ingest(file.filename or "upload.txt", raw, Gemini())
    except ValueError as error:
        raise HTTPException(422, str(error))
    except Exception as error:
        raise failed(error)

@protected.delete("/documents/{doc_id}")
def remove(doc_id: str):
    if not retrieval.delete(doc_id):
        raise HTTPException(404, "Document not found")
    return {"deleted": doc_id}

@protected.post("/ask")
def ask(query: Query):
    try:
        return agent.ask(query.question, query.document_ids, Gemini())
    except Exception as error:
        raise failed(error)

@protected.get("/runs")
def runs():
    with db() as s:
        rows = s.query(Run).order_by(Run.created.desc()).limit(20).all()
        reviews = s.query(Review).all()
        return [{**r.result, "reviews": {v.claim: v.approved for v in reviews if v.run_id == r.id}} for r in rows]

@protected.post("/runs/{run_id}/reviews")
def review(run_id: str, decision: Decision):
    with db() as s:
        run = s.get(Run, run_id)
        if not run or decision.claim < 0 or decision.claim >= len(run.result["citations"]):
            raise HTTPException(404, "Run or claim not found")
        s.merge(Review(run_id=run_id, claim=decision.claim, approved=decision.approved, note=decision.note))
    return {"saved": True}

@protected.post("/guard/check")
def guard_check(body: GuardCheck):
    reason = agent.gate(body.claim, body.quote, {"text": body.source_text})
    return {"passed": reason is None, "reason": reason or "Passed quote and numeric verification"}

@protected.get("/stats")
def stats():
    with db() as s:
        results = [r.result for r in s.query(Run).all()]
        decisions = [v.approved for v in s.query(Review).all()]
    blocked = [b for r in results for b in r["blocked"]]
    return {"runs": len(results),
            "answered": sum(r["status"] == "verified" for r in results),
            "abstained": sum(r["status"] == "abstained" for r in results),
            "blocked_by_code": sum(b["layer"] == "code" for b in blocked),
            "blocked_by_model": sum(b["layer"] == "model" for b in blocked),
            "human_approved": sum(decisions), "human_rejected": len(decisions) - sum(decisions)}

from evaluation.router import router as evaluation_router, configure_runner


def _evaluation_adapter(question: str, doc_ids: list[str] | None = None) -> dict:
    result = agent.ask(question, doc_ids, Gemini())
    citations = result.get("citations") or []
    abstained = bool(result.get("abstained", not citations))
    answer = str(result.get("answer") or " ".join(c.get("claim", "") for c in citations))
    return {"answer": answer, "abstained": abstained, "citations": citations}


configure_runner(_evaluation_adapter)
protected.include_router(evaluation_router)
app.include_router(protected)
