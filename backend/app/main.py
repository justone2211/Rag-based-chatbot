import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import db, storage
from .config import get_settings
from .routes import chat, documents

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.open_pool()           # also creates the pgvector extension + tables
    storage.ensure_bucket()  # private bucket for the original PDFs
    # A restart kills in-flight background indexing; don't leave those rows "processing" forever.
    with db.get_conn() as conn:
        conn.execute(
            "update documents set status = 'failed', error = 'Interrupted by a server restart - upload again' "
            "where status = 'processing'"
        )
    log.info("Startup complete")
    yield
    db.close_pool()


app = FastAPI(title="RAG Document Chatbot API", version="1.0.0", lifespan=lifespan)

_s = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=_s.origins,
    allow_origin_regex=_s.frontend_origin_regex,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(documents.router)
app.include_router(chat.router)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/")
def root():
    return {"name": "RAG Document Chatbot API", "docs": "/docs", "health": "/health"}
