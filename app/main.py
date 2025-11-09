from fastapi import FastAPI
from .routes import upload, evaluate, result
from .config import settings
import os
import subprocess
from .db import engine, Base, DATABASE_URL
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from contextlib import asynccontextmanager


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with create_async_engine(DATABASE_URL.replace("/cvevaluator", ""), echo=True).begin() as conn:
        await conn.execute(text("CREATE DATABASE IF NOT EXISTS cvevaluator"))

    db_engine = create_async_engine(DATABASE_URL, echo=True)
    async with db_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("Database tables ensured.")

    chroma_dir = "./data/chroma/"
    os.makedirs(chroma_dir, exist_ok=True)

    if not os.listdir(chroma_dir):
        try:
            subprocess.run(
                ["python", "./scripts/ingest_documents.py"],
                check=True
            )
            print("System-internal documents successfully ingested to the Chroma.")
        except subprocess.CalledProcessError as e:
            print(f"Failed when running automatic ingestion: {e}")
    else:
        print("Chroma has been filled in by the data.")

    yield
    

app = FastAPI(title='CV Evaluator', lifespan=lifespan)

app.include_router(upload.router)
app.include_router(evaluate.router)
app.include_router(result.router)


@app.get('/')
async def ping():
    return {"message": "Welcome to the Rakamin AI-CV-Evaluator API v1.0"}
