"""PDF -> pages -> chunks -> embeddings -> pgvector."""
import io
import logging
import re

from pypdf import PdfReader

from . import llm
from .config import get_settings
from .db import get_conn

log = logging.getLogger(__name__)
MIN_CHUNK_CHARS = 20


def _vec_to_pg(vec: list[float]) -> str:
    """Format a float list as a pgvector literal, e.g. '[0.1,0.2,...]'."""
    return "[" + ",".join(str(v) for v in vec) + "]"


def extract_pages(data: bytes) -> list[tuple[int, str]]:
    """Return [(page_number starting at 1, cleaned text), ...]."""
    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        reader.decrypt("")  # many "protected" PDFs open with an empty password
    pages: list[tuple[int, str]] = []
    for number, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").replace("\x00", "")  # Postgres rejects NUL bytes
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
        pages.append((number, text))
    return pages


def chunk_text(text: str, size: int, overlap: int) -> list[str]:
    """Sliding window that prefers to break on paragraph / sentence boundaries."""
    text = text.strip()
    if not text:
        return []
    if len(text) <= size:
        return [text]
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            window = text[start:end]
            cut = max(window.rfind("\n\n"), window.rfind(". "), window.rfind("\n"))
            if cut > size * 0.5:
                end = start + cut + 1
        piece = text[start:end].strip()
        if len(piece) >= MIN_CHUNK_CHARS:
            chunks.append(piece)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks


def _mark_failed(doc_id: str, message: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "update documents set status = 'failed', error = %s where id = %s", (message[:500], doc_id)
        )


def process_document(doc_id: str, data: bytes) -> None:
    """Runs in a background task after the upload request has already returned."""
    s = get_settings()
    try:
        pages = extract_pages(data)
        pieces: list[tuple[int, int, str]] = []  # (page, chunk_index, text)
        for page_no, text in pages:
            for idx, chunk in enumerate(chunk_text(text, s.chunk_size, s.chunk_overlap)):
                pieces.append((page_no, idx, chunk))
        if not pieces:
            raise ValueError(
                "No extractable text found. Scanned / image-only PDFs would need OCR, which is not supported."
            )

        vectors = llm.embed_texts([p[2] for p in pieces])
        rows = [
            (doc_id, page, idx, text, _vec_to_pg(vec))
            for (page, idx, text), vec in zip(pieces, vectors)
        ]
        with get_conn() as conn:
            with conn.transaction():
                conn.execute("delete from chunks where document_id = %s", (doc_id,))
                with conn.cursor() as cur:
                    cur.executemany(
                        "insert into chunks (document_id, page_number, chunk_index, content, embedding) "
                        "values (%s, %s, %s, %s, %s)",
                        rows,
                    )
                conn.execute(
                    "update documents set status = 'ready', page_count = %s, chunk_count = %s, error = null "
                    "where id = %s",
                    (len(pages), len(rows), doc_id),
                )
        log.info("Indexed %s: %d pages, %d chunks", doc_id, len(pages), len(rows))
    except Exception as exc:
        log.exception("Failed to process document %s", doc_id)
        try:
            _mark_failed(doc_id, str(exc) or exc.__class__.__name__)
        except Exception:
            log.exception("Could not record failure for %s", doc_id)
