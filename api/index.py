"""Vercel serverless entry: FastAPI app under /api, SQLite in /tmp (ephemeral demo DB, reseeded on cold start)."""
import os, sys
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/savemom.db")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from app.main import app, engine, SessionLocal, seed
from app.models import Base
app.root_path = "/api"
Base.metadata.create_all(engine)
with SessionLocal() as _s:
    seed(_s)
