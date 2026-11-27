import logging
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile

from .. import ingest, storage
from ..config import get_settings
from ..db import get_conn
from ..schemas import DocumentOut

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/documents", tags=["documents"])

COLUMNS = "id, filename, size_bytes, page_count, chunk_count, status, error, created_at"


@router.get("", response_model=list[DocumentOut])
def list_documents():
    with get_conn() as conn:
        return conn.execute(f"select {COLUMNS} from documents order by created_at desc").fetchall()


@router.post("", response_model=DocumentOut, status_code=202)
def upload_document(background: BackgroundTasks, file: UploadFile = File(...)):
    """Store the PDF, create a 'processing' row, index it in the background."""
    settings = get_settings()
    data = file.file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(413, f"File is larger than {settings.max_upload_mb} MB")
    if not data.startswith(b"%PDF"):
        raise HTTPException(400, "Only PDF files are supported")

    filename = file.filename or "document.pdf"
    doc_id = uuid4()
    path = f"{doc_id}/{storage.safe_filename(filename)}"

    try:
        storage.upload_pdf(path, data)
    except Exception as exc:
        log.exception("Storage upload failed")
        raise HTTPException(502, "Could not store the file in Supabase Storage") from exc

    with get_conn() as conn:
        row = conn.execute(
            f"insert into documents (id, filename, storage_path, size_bytes) values (%s, %s, %s, %s) "
            f"returning {COLUMNS}",
            (doc_id, filename, path, len(data)),
        ).fetchone()

    background.add_task(ingest.process_document, str(doc_id), data)
    return row


@router.get("/{doc_id}/url")
def document_url(doc_id: UUID):
    """Short-lived signed URL so the browser can open the original PDF (private bucket)."""
    with get_conn() as conn:
        row = conn.execute("select storage_path from documents where id = %s", (doc_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Document not found")
    return {"url": storage.signed_url(row["storage_path"])}


@router.delete("/{doc_id}", status_code=204)
def delete_document(doc_id: UUID):
    with get_conn() as conn:
        row = conn.execute("delete from documents where id = %s returning storage_path", (doc_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Document not found")
    storage.delete_object(row["storage_path"])  # chunks are removed by ON DELETE CASCADE
