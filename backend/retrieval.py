"""Ingestion and hybrid search: BM25 and dense vectors merged by reciprocal rank fusion.

Uses ChromaDB as the primary vector store. If ChromaDB cannot load in the host
environment (for example, Windows Application Control blocking gRPC native DLLs),
it transparently falls back to SQL-persisted exact cosine similarity via NumPy.
"""
import hashlib
import io
import re
import uuid
import numpy as np
from pypdf import PdfReader
from rank_bm25 import BM25Okapi
from .db import DATA, Chunk, ChunkVector, Document, db


def vectors():
    import chromadb
    client = chromadb.PersistentClient(path=str(DATA / "chroma"))
    return client.get_or_create_collection("chunks_v2", metadata={"hnsw:space": "cosine"})


def vector_backend_name():
    try:
        vectors()
        return "chromadb"
    except Exception:
        return "sql-cosine"


def pages(name, raw):
    if name.lower().endswith(".pdf"):
        parts = [p.extract_text() or "" for p in PdfReader(io.BytesIO(raw)).pages]
    elif name.lower().endswith((".txt", ".md")):
        parts = re.split(r"(?m)^=== page ===\s*$", raw.decode("utf-8", "replace"))
    else:
        raise ValueError("Only PDF, TXT and MD files are supported")
    return [(n, " ".join(t.split())) for n, t in enumerate(parts, 1) if t.strip()]


def tokens(text):
    return re.findall(r"\w+", text.lower()) or ["empty"]


def _sql_vector_query(embedded, doc_ids, limit):
    with db() as s:
        q = s.query(ChunkVector)
        if doc_ids:
            q = q.filter(ChunkVector.doc_id.in_(doc_ids))
        rows = q.all()
    if not rows:
        return []
    ids = [r.id for r in rows]
    matrix = np.asarray([r.embedding for r in rows], dtype=np.float32)
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    matrix = matrix / norms
    ranked = []
    for vec in embedded:
        qv = np.asarray(vec, dtype=np.float32)
        qnorm = np.linalg.norm(qv)
        if qnorm == 0:
            ranked.append([])
            continue
        sims = matrix @ (qv / qnorm)
        order = np.argsort(-sims)[:limit]
        ranked.append([ids[int(i)] for i in order])
    return ranked


def ingest(name, raw, llm):
    digest = hashlib.sha256(raw).hexdigest()
    with db() as s:
        old = s.query(Document).filter_by(digest=digest).first()
        if old:
            return {"document_id": old.id, "duplicate": True}
    doc_id = str(uuid.uuid4())
    chunks = [{"id": str(uuid.uuid4()), "doc_id": doc_id, "page": n, "text": text[i:i + 1100]}
              for n, text in pages(name, raw) for i in range(0, len(text), 900)]
    if not chunks:
        raise ValueError("No readable text. Scanned PDFs need OCR first")
    embeddings = llm.embed([f"title: {name} | text: {c['text']}" for c in chunks])
    backend_used = "chromadb"
    try:
        vectors().upsert(ids=[c["id"] for c in chunks], embeddings=embeddings,
                         metadatas=[{"doc_id": doc_id} for _ in chunks])
    except Exception:
        backend_used = "sql-cosine"
    with db() as s:
        s.add(Document(id=doc_id, name=name, digest=digest))
        s.flush()
        s.add_all([Chunk(**c) for c in chunks])
        s.flush()
        s.add_all([ChunkVector(id=c["id"], doc_id=doc_id, embedding=vec)
                   for c, vec in zip(chunks, embeddings)])
    return {"document_id": doc_id, "chunks": len(chunks), "duplicate": False, "vector_backend": backend_used}


def delete(doc_id):
    with db() as s:
        document = s.get(Document, doc_id)
        if not document:
            return False
        s.query(ChunkVector).filter_by(doc_id=doc_id).delete()
        s.query(Chunk).filter_by(doc_id=doc_id).delete()
        s.delete(document)
    try:
        vectors().delete(where={"doc_id": doc_id})
    except Exception:
        pass
    return True


def search(queries, doc_ids, llm, k=8):
    with db() as s:
        query = s.query(Chunk, Document.name).join(Document)
        if doc_ids:
            query = query.filter(Chunk.doc_id.in_(doc_ids))
        rows = [{"id": c.id, "text": c.text, "page": c.page, "doc": name} for c, name in query.all()]
    if not rows:
        return [], "empty"
    score = {r["id"]: 0.0 for r in rows}
    index = BM25Okapi([tokens(r["text"]) for r in rows])
    for q in queries:
        values = index.get_scores(tokens(q))
        for rank, i in enumerate(sorted(range(len(rows)), key=lambda i: -values[i])[:20]):
            score[rows[i]["id"]] += 1 / (60 + rank)
    mode = "hybrid"
    try:
        embedded = llm.embed([f"task: search result | query: {q}" for q in queries])
        limit = min(len(rows), 20)
        try:
            where = {"where": {"doc_id": {"$in": doc_ids}}} if doc_ids else {}
            found = vectors().query(query_embeddings=embedded, n_results=limit, **where)
            id_lists = found["ids"]
        except Exception:
            id_lists = _sql_vector_query(embedded, doc_ids, limit)
        for ids in id_lists:
            for rank, chunk_id in enumerate(ids):
                if chunk_id in score:
                    score[chunk_id] += 1 / (60 + rank)
    except Exception as error:
        mode = f"keyword only ({type(error).__name__})"
    return sorted(rows, key=lambda r: -score[r["id"]])[:k], mode
