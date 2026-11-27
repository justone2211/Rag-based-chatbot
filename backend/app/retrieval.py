"""Vector similarity search over the chunks table (cosine distance, pgvector)."""
from uuid import UUID

from .db import get_conn


def _vec_to_pg(vec: list[float]) -> str:
    """Format a float list as a pgvector literal, e.g. '[0.1,0.2,...]'."""
    return "[" + ",".join(str(v) for v in vec) + "]"


def search(embedding: list[float], top_k: int, document_ids: list[UUID] | None = None) -> list[dict]:
    q = _vec_to_pg(embedding)
    doc_filter = "and c.document_id = any(%(ids)s)" if document_ids else ""
    sql = f"""
        select c.document_id, d.filename, c.page_number as page, c.content,
               1 - (c.embedding <=> %(q)s::vector) as score
        from chunks c
        join documents d on d.id = c.document_id
        where d.status = 'ready' {doc_filter}
        order by c.embedding <=> %(q)s::vector
        limit %(k)s
    """
    params: dict = {"q": q, "k": top_k}
    if document_ids:
        params["ids"] = document_ids
    with get_conn() as conn:
        return conn.execute(sql, params).fetchall()
