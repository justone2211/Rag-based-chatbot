"""Postgres access: schema bootstrap + a small connection pool with pgvector registered."""
import logging
from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import get_settings

log = logging.getLogger(__name__)

SCHEMA_PATH = Path(__file__).parent / "schema.sql"
_pool: ConnectionPool | None = None


def init_schema() -> None:
    """Create the schema and migrate the old embedding dimension if needed."""
    url = get_settings().database_url
    with psycopg.connect(url, autocommit=True, prepare_threshold=None) as conn:
        conn.execute("create extension if not exists vector")
        existing_type = conn.execute(
            "select format_type(a.atttypid, a.atttypmod) "
            "from pg_attribute a "
            "where a.attrelid = to_regclass('public.chunks') "
            "and a.attname = 'embedding' and not a.attisdropped"
        ).fetchone()
        if existing_type and existing_type[0] in {"vector(384)", "vector(1536)"}:
            log.warning(
                "Migrating chunks from %s to vector(768); "
                "old chunks will be removed and documents must be re-uploaded",
                existing_type[0],
            )
            with conn.transaction():
                conn.execute(
                    "update public.documents set status = 'failed', chunk_count = 0, "
                    "error = 'Re-upload required after embedding dimension change'"
                )
                conn.execute("drop table public.chunks")
                conn.execute(SCHEMA_PATH.read_text())
        else:
            if existing_type and existing_type[0] != "vector(768)":
                raise RuntimeError(
                    "Unsupported chunks.embedding type "
                    f"{existing_type[0]!r}; expected vector(768), vector(384), or vector(1536)"
                )
            conn.execute(SCHEMA_PATH.read_text())
    log.info("Database schema is ready")


def _configure(conn: psycopg.Connection) -> None:
    register_vector(conn)


def open_pool() -> None:
    global _pool
    init_schema()
    _pool = ConnectionPool(
        get_settings().database_url,
        min_size=1,
        max_size=8,
        open=False,
        configure=_configure,
        # prepare_threshold=None -> works behind Supabase's pgbouncer poolers too
        kwargs={"autocommit": True, "prepare_threshold": None, "row_factory": dict_row},
    )
    _pool.open(wait=True, timeout=30)


def close_pool() -> None:
    if _pool is not None:
        _pool.close()


def get_conn():
    """Usage: `with get_conn() as conn: conn.execute(...)`"""
    if _pool is None:
        raise RuntimeError("Database pool is not open")
    return _pool.connection()
