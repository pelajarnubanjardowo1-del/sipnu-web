import os
from supabase import create_client, Client

SUPABASE_URL = os.environ.get("SUPABASE_URL")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY")
BUCKET = "pdfs"

supabase: Client | None = None
if SUPABASE_URL and SUPABASE_KEY:
    try:
        supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
    except Exception:
        supabase = None


def is_active() -> bool:
    return supabase is not None


def upload_pdf(file_storage, remote_path: str) -> str | None:
    """Unggah file PDF ke Supabase Storage. Mengembalikan path jika berhasil."""
    if not supabase or not file_storage or not file_storage.filename:
        return None
    try:
        file_storage.stream.seek(0)
        data = file_storage.stream.read()
    except Exception:
        return None
    if not data:
        return None
    supabase.storage.from_(BUCKET).upload(
        remote_path, data,
        {"content-type": "application/pdf", "upsert": "true"},
    )
    return remote_path


def download_pdf(remote_path: str) -> bytes | None:
    """Unduh file PDF dari Supabase Storage."""
    if not supabase or not remote_path:
        return None
    try:
        return supabase.storage.from_(BUCKET).download(remote_path)
    except Exception:
        return None


def delete_pdf(remote_path: str) -> bool:
    """Hapus file PDF dari Supabase Storage."""
    if not supabase or not remote_path:
        return False
    try:
        supabase.storage.from_(BUCKET).remove([remote_path])
        return True
    except Exception:
        return False


def public_url(remote_path: str) -> str:
    """URL publik untuk mengakses PDF (bucket harus public)."""
    if not SUPABASE_URL or not remote_path:
        return ""
    return f"{SUPABASE_URL}/storage/v1/object/public/{BUCKET}/{remote_path}"