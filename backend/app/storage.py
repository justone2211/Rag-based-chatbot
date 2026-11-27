"""Supabase Storage helper (talks to the Storage REST API with the service key)."""
import logging
import re
from urllib.parse import quote

import httpx

from .config import get_settings

log = logging.getLogger(__name__)
TIMEOUT = 60


def _base() -> str:
    return get_settings().supabase_url.rstrip("/") + "/storage/v1"


def _headers() -> dict[str, str]:
    key = get_settings().supabase_service_key
    return {"apikey": key, "Authorization": f"Bearer {key}"}


def _get_bucket(bucket_id: str) -> dict | None:
    response = httpx.get(f"{_base()}/bucket", headers=_headers(), timeout=TIMEOUT)
    response.raise_for_status()
    return next((item for item in response.json() if item.get("id") == bucket_id), None)


def _object_url(path: str) -> str:
    return f"{_base()}/object/{get_settings().supabase_bucket}/{quote(path)}"


def safe_filename(name: str) -> str:
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._") or "document.pdf"
    return name[:120]


def ensure_bucket() -> None:
    """Create the private bucket if missing and fail for other storage errors."""
    bucket = get_settings().supabase_bucket
    existing = _get_bucket(bucket)
    if existing is not None:
        if existing.get("public") is not False:
            raise RuntimeError(f"Supabase Storage bucket {bucket!r} must be private")
        log.info("Supabase Storage bucket %s already exists", bucket)
        return

    r = httpx.post(
        f"{_base()}/bucket",
        headers=_headers(),
        json={"id": bucket, "name": bucket, "public": False},
        timeout=TIMEOUT,
    )
    if r.status_code in (200, 201):
        log.info("Created private Supabase Storage bucket %s", bucket)
        return
    if r.status_code in (400, 409):
        existing = _get_bucket(bucket)
        if existing is not None and existing.get("public") is False:
            log.info("Supabase Storage bucket %s already exists", bucket)
            return
    r.raise_for_status()


def upload_pdf(path: str, data: bytes) -> None:
    r = httpx.post(
        _object_url(path),
        headers={**_headers(), "Content-Type": "application/pdf", "x-upsert": "true"},
        content=data,
        timeout=TIMEOUT,
    )
    r.raise_for_status()


def signed_url(path: str, expires_in: int = 3600) -> str:
    bucket = get_settings().supabase_bucket
    r = httpx.post(
        f"{_base()}/object/sign/{bucket}/{quote(path)}",
        headers=_headers(),
        json={"expiresIn": expires_in},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    rel = r.json().get("signedURL") or r.json().get("signedUrl")
    if rel.startswith("http"):
        return rel
    if rel.startswith("/storage/v1"):
        return get_settings().supabase_url.rstrip("/") + rel
    return _base() + rel


def delete_object(path: str) -> None:
    bucket = get_settings().supabase_bucket
    r = httpx.request(
        "DELETE", f"{_base()}/object/{bucket}", headers=_headers(), json={"prefixes": [path]}, timeout=TIMEOUT
    )
    if r.status_code >= 400:
        log.warning("Could not delete %s from storage: %s", path, r.text)
