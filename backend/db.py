"""SQL persistence: SQLite by default, PostgreSQL through DATABASE_URL."""
import os
from contextlib import contextmanager
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import JSON, Boolean, Column, Float, ForeignKey, Integer, String, Text, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()
DATA = Path(os.getenv("DATA_DIR") or "data")
DATA.mkdir(parents=True, exist_ok=True)
URL = os.getenv("DATABASE_URL") or f"sqlite:///{DATA / 'trustrag_v2.db'}"
engine = create_engine(URL, connect_args={"check_same_thread": False} if URL.startswith("sqlite") else {})
Base = declarative_base()
Session = sessionmaker(engine, expire_on_commit=False)

class Document(Base):
    __tablename__ = "documents"
    id = Column(String, primary_key=True)
    name = Column(String)
    digest = Column(String, unique=True)

class Chunk(Base):
    __tablename__ = "chunks"
    id = Column(String, primary_key=True)
    doc_id = Column(String, ForeignKey("documents.id"), index=True)
    page = Column(Integer)
    text = Column(Text)

class ChunkVector(Base):
    __tablename__ = "chunk_vectors"
    id = Column(String, ForeignKey("chunks.id"), primary_key=True)
    doc_id = Column(String, ForeignKey("documents.id"), index=True)
    embedding = Column(JSON)

class Run(Base):
    __tablename__ = "runs"
    id = Column(String, primary_key=True)
    created = Column(Float, index=True)
    result = Column(JSON)

class Review(Base):
    __tablename__ = "reviews"
    run_id = Column(String, ForeignKey("runs.id"), primary_key=True)
    claim = Column(Integer, primary_key=True)
    approved = Column(Boolean)
    note = Column(Text)

Base.metadata.create_all(engine)

@contextmanager
def db():
    with Session() as session, session.begin():
        yield session
