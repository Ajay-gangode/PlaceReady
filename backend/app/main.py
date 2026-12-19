"""Run from the backend folder:  uvicorn app.main:app --reload   then open http://localhost:8000"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .config import GROQ_API_KEY, GROQ_MODEL
from .db import db, init_indexes
from .routers import auth, tests

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await init_indexes()
    except Exception as exc:
        raise RuntimeError("Could not connect to MongoDB. Check MONGODB_URI in backend/.env (for Atlas also add "
                           f"your IP under Network Access). Original error: {exc}") from exc
    if not GROQ_API_KEY:
        print("WARNING: GROQ_API_KEY is empty. Questions cannot be written until you set it in backend/.env")
    yield


app = FastAPI(title="PlaceReady", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(tests.router)


@app.get("/api/health")
async def health():
    try:
        await db.command("ping")
        database = True
    except Exception:
        database = False
    return {"database": database, "groq_key_set": bool(GROQ_API_KEY), "model": GROQ_MODEL}


app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")   # the website itself
