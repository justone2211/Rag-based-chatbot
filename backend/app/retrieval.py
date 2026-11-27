"""Vector similarity search over the chunks table (cosine distance, pgvector)."""
from uuid import UUID

import numpy as np

from .db import get_conn


def search(embedding: list[float], top_k: int, document_ids: list[UUID] | None = None) -> list[dict]:
    q = np.array(embedding, dtype=np.float32)
    doc_filter = "and c.document_id = any(%(ids)s)" if document_ids else ""
    sql = f"""
        select c.document_id, d.filename, c.page_number as page, c.content,
               1 - (c.embedding <=> %(q)s) as score
        from chunks c
        join documents d on d.id = c.document_id
        where d.status = 'ready' {doc_filter}
        order by c.embedding <=> %(q)s
        limit %(k)s
    """
    params: dict = {"q": q, "k": top_k}
    if document_ids:
        params["ids"] = document_ids
    with get_conn() as conn:
        return conn.execute(sql, params).fetchall()
