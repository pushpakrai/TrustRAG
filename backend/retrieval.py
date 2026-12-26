"""Ingestion and hybrid search: BM25 and Chroma vectors merged by reciprocal rank fusion."""
import hashlib, io, re, uuid
from pypdf import PdfReader
from rank_bm25 import BM25Okapi
from .db import DATA, Chunk, Document, db

def vectors():
    import chromadb
    client = chromadb.PersistentClient(path=str(DATA / "chroma"))
    return client.get_or_create_collection("chunks_v2", metadata={"hnsw:space": "cosine"})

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
    vectors().upsert(ids=[c["id"] for c in chunks], embeddings=embeddings,
                     metadatas=[{"doc_id": doc_id} for _ in chunks])
    with db() as s:
        s.add(Document(id=doc_id, name=name, digest=digest))
        s.flush()
        s.add_all([Chunk(**c) for c in chunks])
    return {"document_id": doc_id, "chunks": len(chunks), "duplicate": False}

def delete(doc_id):
    with db() as s:
        document = s.get(Document, doc_id)
        if not document:
            return False
        s.query(Chunk).filter_by(doc_id=doc_id).delete()
        s.delete(document)
    vectors().delete(where={"doc_id": doc_id})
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
        where = {"where": {"doc_id": {"$in": doc_ids}}} if doc_ids else {}
        embedded = llm.embed([f"task: search result | query: {q}" for q in queries])
        found = vectors().query(query_embeddings=embedded, n_results=min(len(rows), 20), **where)
        for ids in found["ids"]:
            for rank, chunk_id in enumerate(ids):
                if chunk_id in score:
                    score[chunk_id] += 1 / (60 + rank)
    except Exception as error:
        mode = f"keyword only ({type(error).__name__})"
    return sorted(rows, key=lambda r: -score[r["id"]])[:k], mode
