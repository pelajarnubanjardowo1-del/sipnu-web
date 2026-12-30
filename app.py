import bleach
from flask_compress import Compress
from sqlalchemy.orm import selectinload

import json
import smtplib
import secrets
from email.mime.text import MIMEText
import os
import io
import re
import time
import uuid
from datetime import datetime, timedelta
from functools import wraps
from urllib.parse import quote_plus

import click
import requests
from dotenv import load_dotenv
from flask import (Flask, flash, g, redirect, render_template, request,
                   session, url_for, abort, make_response, jsonify, send_file)
from flask_wtf.csrf import CSRFError, CSRFProtect
from PIL import Image
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
from whitenoise import WhiteNoise
from models import (
    DAFTAR_KATEGORI, Berita, Pengguna, ProfilKonten, PendaftarPengurus,
    ResetToken, Buku, Album, Foto, Pengurus, Proker, Alumni,
    Administrasi, Tutorial, FAQ, VisiMisi, db, sekarang_wib
)
from storage_pdf import (
    upload_pdf, download_pdf, delete_pdf, public_url,
    supabase as _storage_supabase, is_active as storage_pdf_aktif,
)
PAKAI_SUPABASE = storage_pdf_aktif()
import hashlib

def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

# Muat .env SEBELUM Config dibaca
load_dotenv()

# ── Config — dengan fallback jika config.py belum ada ──────────────────
try:
    from config import Config
except ImportError:
    import warnings
    warnings.warn("config.py tidak ditemukan — memakai default bawaan app.py")

    class Config:
        SECRET_KEY = os.environ.get('SECRET_KEY', 'dev')
        LOGIN_WINDOW_SEC = 900
        LOGIN_MAX_ATTEMPTS = 5
        UPLOAD_FOLDER = os.path.join('static', 'uploads')
        ALLOWED_EXTENSIONS = {'jpg', 'jpeg', 'png', 'webp'}
        PERMANENT_SESSION_LIFETIME = timedelta(days=14)
        MAX_CONTENT_LENGTH = 50 * 1024 * 1024
        MAIL_SERVER = os.environ.get('MAIL_SERVER', 'smtp.gmail.com')
        MAIL_PORT = int(os.environ.get('MAIL_PORT', 587))
        MAIL_USE_TLS = True
        MAIL_USERNAME = os.environ.get('MAIL_USERNAME')
        MAIL_PASSWORD = os.environ.get('MAIL_PASSWORD')
        MAIL_DEFAULT_SENDER = os.environ.get('MAIL_FROM', 'noreply@banjardowo.id')
        RESET_TOKEN_EXPIRY = timedelta(hours=1)
        SQLALCHEMY_DATABASE_URI = os.getenv('DATABASE_URL') or 'sqlite:///sipnu.db'

# ============================================================================
# 1. BUAT APP
# ============================================================================
app = Flask(__name__)
Compress(app)
app.wsgi_app = WhiteNoise(app.wsgi_app, root=app.static_folder, prefix="static/")
app.config["WHITENOISE_MAX_AGE"] = 60 * 60 * 24 * 30  # cache 30 hari

# ============================================================================
# 2. KONFIGURASI
# ============================================================================
def _ambil_secret_key() -> str:
    kunci = os.environ.get("SECRET_KEY")
    if kunci:
        return kunci
    if os.environ.get("RENDER"):
        raise RuntimeError("SECRET_KEY belum diatur di Environment Render.")
    return "kunci-pengembangan-hanya-lokal"


def _url_database() -> str:
    alamat = os.environ.get("DATABASE_URL", "sqlite:///sipnu.db").strip().strip("\"'")
    for awalan in ("postgres://", "postgresql://"):
        if alamat.startswith(awalan):
            return "postgresql+psycopg://" + alamat[len(awalan):]
    return alamat


app.config.from_object(Config)
app.config.update(
    SECRET_KEY=_ambil_secret_key(),
    SQLALCHEMY_DATABASE_URI=_url_database(),
    SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True, "pool_recycle": 280},
    MAX_CONTENT_LENGTH=50 * 1024 * 1024,
    UPLOAD_FOLDER=os.path.join(app.static_folder, "uploads"),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=bool(os.environ.get("RENDER") or
                                os.environ.get("FLASK_ENV") == "production"),
    PERMANENT_SESSION_LIFETIME=timedelta(days=14),
    LOGIN_WINDOW_SEC=getattr(Config, "LOGIN_WINDOW_SEC", 900),
    LOGIN_MAX_ATTEMPTS=getattr(Config, "LOGIN_MAX_ATTEMPTS", 5),
    ALLOWED_EXTENSIONS=getattr(Config, "ALLOWED_EXTENSIONS",
                                {"jpg", "jpeg", "png", "webp"}),
    RESET_TOKEN_EXPIRY=getattr(Config, "RESET_TOKEN_EXPIRY", timedelta(hours=1)),
    MAIL_SERVER=getattr(Config, "MAIL_SERVER", "smtp.gmail.com"),
    MAIL_PORT=getattr(Config, "MAIL_PORT", 587),
    MAIL_USE_TLS=getattr(Config, "MAIL_USE_TLS", True),
    MAIL_USERNAME=getattr(Config, "MAIL_USERNAME", None),
    MAIL_PASSWORD=getattr(Config, "MAIL_PASSWORD", None),
    MAIL_DEFAULT_SENDER=getattr(Config, "MAIL_DEFAULT_SENDER", "noreply@banjardowo.id"),
)

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1)

db.init_app(app)
CSRFProtect(app)
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

limiter = Limiter(
    key_func=get_remote_address,
    app=app,
    storage_uri=os.environ.get("RATELIMIT_STORAGE_URI", "memory://"),
    default_limits=[],
)

PAKAI_CLOUDINARY = bool(os.environ.get("CLOUDINARY_URL"))
if PAKAI_CLOUDINARY:
    import cloudinary
    import cloudinary.uploader

# ============================================================================
# 3. KONSTANTA
# ============================================================================
EKSTENSI_BOLEH = {"jpg", "jpeg", "png", "webp"}
LOKASI_KANTOR = "Jl. Semeru, Banjardowo, Kec. Jombang, Kabupaten Jombang, Jawa Timur 61419"
LOKASI_MAPS_QUERY = "-7.534032564203777,112.1999285172928"
URL_FORM_PENDAFTARAN = os.environ.get(
    "URL_FORM_PENDAFTARAN",
    "https://forms.gle/iXRGKkm6jE8m6W3W8"
)

ALIAS_TAB = {
    "admin_tambah": "admin",
    "admin_ubah": "admin",
    "detail": "beranda",
    "daftar": "login",
    "foto": "beranda",
}

POLA_USERNAME = re.compile(r"^[a-z0-9_]{3,30}$")
POLA_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
HASH_PURA = generate_password_hash("kata-sandi-pura-pura")

# ============================================================================
# 8c. HELPER PDF TERPADU (Supabase + fallback lokal)
# ============================================================================
def simpan_pdf(file_pdf, subfolder="administrasi", max_size_mb=20):
    """Simpan PDF ke Supabase jika aktif, else lokal. Return path tersimpan.

    Path yang mengandung '/' = Supabase (remote).
    Path tanpa '/'         = lokal di static/uploads/<subfolder>/.
    """
    validasi_pdf(file_pdf, max_size_mb=max_size_mb)
    nama_asli = secure_filename(file_pdf.filename)
    nama_file = f"{int(time.time())}_{nama_asli}"

    if PAKAI_SUPABASE:
        remote_path = f"{subfolder}/{nama_file}"
        file_pdf.stream.seek(0)
        hasil = upload_pdf(file_pdf, remote_path)
        if not hasil:
            raise ValueError("Gagal mengunggah PDF ke storage Supabase.")
        return remote_path
    else:
        folder = os.path.join(app.root_path, "static", "uploads", subfolder)
        os.makedirs(folder, exist_ok=True)
        file_pdf.stream.seek(0)
        file_pdf.save(os.path.join(folder, nama_file))
        return nama_file


def hapus_pdf(file_pdf, subfolder="administrasi"):
    """Hapus PDF dari storage (Supabase atau lokal)."""
    if not file_pdf:
        return
    if file_pdf.startswith("http"):
        return  # URL publik eksternal — tidak bisa dihapus
    if "/" in file_pdf:
        delete_pdf(file_pdf)
        return
    folder = os.path.join(app.root_path, "static", "uploads", subfolder)
    jalur = os.path.join(folder, file_pdf)
    if os.path.exists(jalur):
        try:
            os.remove(jalur)
        except OSError:
            pass


def ambil_pdf_bytes(file_pdf, subfolder="administrasi"):
    """Ambil PDF sebagai bytes. Coba Supabase dulu, lalu lokal."""
    if not file_pdf:
        return None

    if file_pdf.startswith("http"):
        try:
            r = requests.get(file_pdf, timeout=15)
            r.raise_for_status()
            return r.content
        except Exception:
            return None

    if "/" in file_pdf:
        data = download_pdf(file_pdf)
        if data is not None:
            return data

    # Fallback lokal (ambil nama file terakhir)
    nama = file_pdf.split("/")[-1]
    folder = os.path.join(app.root_path, "static", "uploads", subfolder)
    jalur = os.path.join(folder, nama)
    if os.path.exists(jalur):
        try:
            with open(jalur, "rb") as f:
                return f.read()
        except OSError:
            pass
    return None


@app.template_global("pdf_url")
def pdf_url(file_pdf, subfolder="administrasi"):
    """URL publik untuk view PDF."""
    if not file_pdf:
        return ""
    if file_pdf.startswith("http"):
        return file_pdf
    if "/" in file_pdf:
        url = public_url(file_pdf)
        if url:
            return url
    return url_for("static", filename=f"uploads/{subfolder}/{file_pdf.split('/')[-1]}")

# ============================================================================
# 3b. HELPER PAGINASI & FILTER TEMPLATE
# ============================================================================
def _to_int(val, default=1):
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def paginasi_query(query, page, per_page):
    page = max(1, _to_int(page, 1))
    per_page = max(1, per_page)
    total = query.count()
    total_pages = max(1, (total + per_page - 1) // per_page) if total else 1
    page = min(page, total_pages)
    items = query.offset((page - 1) * per_page).limit(per_page).all()
    return {
        "items": items,
        "total": total,
        "page": page,
        "total_pages": total_pages,
        "per_page": per_page,
    }


def paginasi_list(items, page, per_page):
    page = max(1, _to_int(page, 1))
    per_page = max(1, per_page)
    total = len(items)
    total_pages = max(1, (total + per_page - 1) // per_page) if total else 1
    page = min(page, total_pages)
    start = (page - 1) * per_page
    return {
        "items": items[start:start + per_page],
        "total": total,
        "page": page,
        "total_pages": total_pages,
        "per_page": per_page,
    }
    
def filter_kategori(query, kolom, kategori: str):
    """Filter kolom kategori (comma-separated) agar cocok persis satu kategori.

    - 'Lainnya' → semua yang kategorinya TIDAK ada di DAFTAR_KATEGORI
    - k       → cocok bila kolom == k, atau k berada di awal/akhir/tengah
                daftar dipisah koma.
    """
    if kategori == "Lainnya":
        return query.filter(~kolom.in_(DAFTAR_KATEGORI))

    return query.filter(
        db.or_(
            kolom == kategori,
            kolom.like(f"{kategori},%"),
            kolom.like(f"%,{kategori}"),
            kolom.like(f"%,{kategori},%"),
        )
    )

@app.template_filter("combine")
def _combine(d, extra):
    hasil = dict(d or {})
    hasil.update(extra or {})
    return hasil


@app.template_filter("urlencode")
def _urlencode(d):
    from urllib.parse import urlencode, quote_plus
    if isinstance(d, str):
        return quote_plus(d)
    return urlencode(d)


def bersihkan_html(teks):
    if not teks:
        return teks
    tags_diizinkan = [
        'p', 'br', 'strong', 'b', 'em', 'i', 'u', 'h2', 'h3', 'h4',
        'ul', 'ol', 'li', 'a', 'img', 'blockquote', 'figure', 'figcaption',
        'span', 'div', 'iframe'
    ]
    atribut_diizinkan = {
        'a': ['href', 'target', 'rel'],
        'img': ['src', 'alt', 'style', 'class', 'width', 'height'],
        'iframe': ['src', 'width', 'height', 'frameborder', 'allowfullscreen'],
        '*': ['class', 'style']
    }
    return bleach.clean(teks, tags=tags_diizinkan, attributes=atribut_diizinkan, strip=True)

def bersihkan_teks_profil(teks):
    """Buang URL gambar lokal yang tidak sengaja ikut tertempel ke teks profil."""
    if not teks:
        return ""
    # Hapus URL lokal / static/uploads atau URL gambar yang menempel di teks
    teks = re.sub(
        r',?\s*https?://[^\s,]*(?:/static/uploads/|\.(?:jpg|jpeg|png|webp))[^\s,]*',
        '', teks, flags=re.IGNORECASE
    )
    teks = re.sub(
        r',?\s*/static/uploads/[^\s,]*',
        '', teks, flags=re.IGNORECASE
    )
    return teks.strip(" ,\n\r\t")

def ambil_foto_detail(konten):
    """Mengembalikan list dict [{'file': ..., 'posisi': 'atas|tengah|bawah'}]."""
    if not konten:
        return []

    # Jika sudah ada foto_detail (JSON), pakai itu
    if konten.foto_detail:
        try:
            data = json.loads(konten.foto_detail)
            if isinstance(data, list):
                hasil = []
                for item in data:
                    if isinstance(item, dict) and item.get("file"):
                        pos = item.get("posisi", "tengah")
                        if pos not in ("atas", "tengah", "bawah"):
                            pos = "tengah"
                        hasil.append({"file": item["file"], "posisi": pos})
                return hasil
        except Exception:
            pass

    # Fallback: migrasi dari kolom lama `foto` + `posisi_foto`
    if konten.foto:
        pos_default = konten.posisi_foto if konten.posisi_foto in ("atas", "tengah", "bawah") else "tengah"
        hasil = []
        for f in konten.foto.split(","):
            f = f.strip()
            if f:
                hasil.append({"file": f, "posisi": pos_default})
        return hasil

    return []
def simpan_foto_detail(konten, daftar):
    """Menyimpan list dict ke konten.foto_detail (JSON) + sinkron kolom foto."""
    konten.foto_detail = json.dumps(daftar) if daftar else None
    konten.foto = ",".join([x["file"] for x in daftar]) if daftar else None

# ============================================================================
# 4. HELPER KEAMANAN — RATE LIMIT
# ============================================================================
_login_attempts: dict[str, list[float]] = {}


def _ip_client() -> str:
    xff = request.headers.get("X-Forwarded-For", "")
    if xff:
        return xff.split(",")[0].strip()
    return request.remote_addr or "unknown"


def login_diblokir() -> bool:
    now = time.time()
    window = app.config.get("LOGIN_WINDOW_SEC", 900)
    batas = app.config.get("LOGIN_MAX_ATTEMPTS", 5)
    arr = [t for t in _login_attempts.get(_ip_client(), []) if now - t < window]
    _login_attempts[_ip_client()] = arr
    return len(arr) >= batas


def catat_login_gagal() -> None:
    _login_attempts.setdefault(_ip_client(), []).append(time.time())


def reset_login_gagal() -> None:
    _login_attempts.pop(_ip_client(), None)

# ============================================================================
# 5. HELPER VALIDASI
# ============================================================================
def validasi_daftar(data: dict) -> dict:
    err = {}

    nama = (data.get("nama_lengkap") or "").strip()
    if len(nama) < 3:
        err["nama_lengkap"] = "Nama minimal 3 karakter."
    elif len(nama) > 80:
        err["nama_lengkap"] = "Nama maksimal 80 karakter."

    user = (data.get("username") or "").strip().lower()
    if not POLA_USERNAME.match(user):
        err["username"] = ("Username 3–30 karakter, hanya huruf kecil, "
                           "angka, dan garis bawah.")

    email = (data.get("email") or "").strip().lower()
    if not POLA_EMAIL.match(email):
        err["email"] = "Format email tidak valid."

    pw = data.get("password") or ""
    if len(pw) < 8:
        err["password"] = "Kata sandi minimal 8 karakter."
    elif len(pw) > 128:
        err["password"] = "Kata sandi maksimal 128 karakter."
    elif user and pw.lower() == user:
        err["password"] = "Kata sandi tidak boleh sama dengan username."

    if pw != (data.get("ulang") or ""):
        err["ulang"] = "Konfirmasi kata sandi tidak cocok."

    return err

# ============================================================================
# 6. HELPER PASSWORD
# ============================================================================
def hash_password(pw: str) -> str:
    return generate_password_hash(pw, method="scrypt")

def cek_password(user, pw: str) -> bool:
    if not user:
        return False
    try:
        return check_password_hash(user.password_hash, pw)
    except Exception:
        return False

def validasi_pdf(file, max_size_mb=50):
    if not file or not file.filename:
        raise ValueError("File PDF wajib diunggah.")
    if not file.filename.lower().endswith(".pdf"):
        raise ValueError("Format file harus PDF.")

    file.stream.seek(0, 2)
    size = file.stream.tell()
    file.stream.seek(0)
    if size > max_size_mb * 1024 * 1024:
        raise ValueError(f"Ukuran PDF maksimal {max_size_mb} MB.")

    header = file.stream.read(5)
    file.stream.seek(0)
    if header != b"%PDF-":
        raise ValueError("File bukan PDF yang valid.")

    return True

# ============================================================================
# 7. HELPER USER
# ============================================================================
def user_username_ada(username: str) -> bool:
    return Pengguna.query.filter_by(username=username).first() is not None


def user_email_ada(email: str) -> bool:
    return Pengguna.query.filter_by(email=email).first() is not None


def cari_user_by_identitas(identitas: str):
    return Pengguna.query.filter(
        (Pengguna.username == identitas) | (Pengguna.email == identitas)
    ).first()


def simpan_user_baru(nama_lengkap: str, username: str, email: str,
                     password_hash: str) -> Pengguna:
    user = Pengguna(
        nama_lengkap=nama_lengkap,
        username=username,
        email=email,
        password_hash=password_hash,
        peran="anggota",
    )
    db.session.add(user)
    db.session.commit()
    return user

# ============================================================================
# 8. HELPER UPLOAD FOTO
# ============================================================================
def ekstensi_diizinkan(nama_file: str) -> bool:
    if "." not in nama_file:
        return False
    ekst = nama_file.rsplit(".", 1)[1].lower()
    return ekst in app.config.get("ALLOWED_EXTENSIONS", EKSTENSI_BOLEH)


def simpan_foto(file):
    if not file or not file.filename:
        return None

    ekstensi = os.path.splitext(file.filename)[1].lower().lstrip(".")
    if ekstensi not in EKSTENSI_BOLEH:
        raise ValueError("Format foto harus JPG, PNG, atau WEBP.")

    try:
        with Image.open(file.stream) as gambar:
            gambar.verify()
    except Exception:
        raise ValueError("File yang diunggah bukan gambar yang valid.")

    file.stream.seek(0)
    nama = uuid.uuid4().hex

    if PAKAI_CLOUDINARY:
        try:
            hasil = cloudinary.uploader.upload(
                file.stream, folder="sipnu", public_id=nama,
                resource_type="image",
                transformation=[{"width": 1600, "crop": "limit"},
                                {"quality": "auto"}])
        except Exception as e:
            app.logger.exception("Unggah ke Cloudinary gagal")
            alasan = " ".join(str(e).split())[:200] or type(e).__name__
            raise ValueError(f"Foto gagal diunggah. Alasan: {alasan}")
        return hasil["secure_url"]

    nama = f"{nama}.{ekstensi}"
    file.save(os.path.join(app.config["UPLOAD_FOLDER"], nama))
    return nama


def hapus_foto(nama):
    if not nama or nama.startswith("http"):
        return
    jalur = os.path.join(app.config["UPLOAD_FOLDER"], nama)
    if os.path.exists(jalur):
        try:
            os.remove(jalur)
        except OSError:
            pass


@app.template_global("foto_url")
def foto_url(nama):
    if not nama:
        return ""
    return nama if nama.startswith("http") else url_for(
        "static", filename="uploads/" + nama)

# ============================================================================
# 8b. HELPER PENGIRIM EMAIL
# ============================================================================
def kirim_email_reset(ke, link):
    if not app.config.get('MAIL_USERNAME'):
        app.logger.warning('=' * 60)
        app.logger.warning(f'[DEV MODE] Tautan Reset Password untuk {ke}:')
        app.logger.warning(link)
        app.logger.warning('=' * 60)
        return True

    pesan = (
        f"Halo,\n\n"
        f"Kami menerima permintaan untuk mengatur ulang kata sandi akun SIPNU Anda.\n"
        f"Silakan klik tautan di bawah ini untuk membuat kata sandi baru:\n\n"
        f"{link}\n\n"
        f"Tautan ini hanya berlaku selama 1 jam dan hanya bisa digunakan satu kali.\n"
        f"Jika Anda tidak merasa meminta reset kata sandi, abaikan email ini.\n\n"
        f"Salam,\nPengurus PR IPNU IPPNU Desa Banjardowo"
    )

    msg = MIMEText(pesan, 'plain', 'utf-8')
    msg['Subject'] = 'Atur Ulang Kata Sandi — SIPNU'
    msg['From'] = app.config['MAIL_DEFAULT_SENDER']
    msg['To'] = ke

    try:
        with smtplib.SMTP(app.config['MAIL_SERVER'], app.config['MAIL_PORT']) as s:
            if app.config.get('MAIL_USE_TLS'):
                s.starttls()
            s.login(app.config['MAIL_USERNAME'], app.config['MAIL_PASSWORD'])
            s.send_message(msg)
        return True
    except Exception as e:
        app.logger.error(f'Gagal mengirim email ke {ke}: {e}')
        return False

# ============================================================================
# 9. MIGRASI
# ============================================================================
def migrasi_admin_lama():
    if not inspect(db.engine).has_table("admin"):
        return
    baris = db.session.execute(
        text("SELECT username, password_hash FROM admin")).all()
    for username, sandi_hash in baris:
        if not Pengguna.query.filter_by(username=username).first():
            db.session.add(Pengguna(
                nama_lengkap=username.title(), username=username,
                email=f"{username}@admin.lokal",
                password_hash=sandi_hash, peran="admin"))
    db.session.commit()


def migrasi_kolom_pendaftar():
    insp = inspect(db.engine)
    if not insp.has_table("pendaftar_pengurus"):
        return
    kolom_ada = {k["name"] for k in insp.get_columns("pendaftar_pengurus")}
    if "link_grub" not in kolom_ada:
        db.session.execute(text(
            "ALTER TABLE pendaftar_pengurus ADD COLUMN link_grub VARCHAR(255)"))
    if "sinkron_gsheet" not in kolom_ada:
        db.session.execute(text(
            "ALTER TABLE pendaftar_pengurus ADD COLUMN sinkron_gsheet "
            "BOOLEAN DEFAULT FALSE"))
    db.session.commit()


def migrasi_kolom_buku():
    insp = inspect(db.engine)
    if not insp.has_table("buku"):
        return
    kolom_ada = {k["name"] for k in insp.get_columns("buku")}
    if "status" not in kolom_ada:
        db.session.execute(text(
            "ALTER TABLE buku ADD COLUMN status VARCHAR(20) "
            "NOT NULL DEFAULT 'published'"))
    if "views" not in kolom_ada:
        db.session.execute(text(
            "ALTER TABLE buku ADD COLUMN views INTEGER NOT NULL DEFAULT 0"))
    if "waktu" not in kolom_ada:
        db.session.execute(text(
            "ALTER TABLE buku ADD COLUMN waktu TIMESTAMP"))
    db.session.commit()

def migrasi_kolom_profil():
    insp = inspect(db.engine)
    if not insp.has_table("profil_konten"):
        return
    kolom_ada = {k["name"] for k in insp.get_columns("profil_konten")}
    if "posisi_foto" not in kolom_ada:
        db.session.execute(text(
            "ALTER TABLE profil_konten ADD COLUMN posisi_foto VARCHAR(20) "
            "NOT NULL DEFAULT 'tengah'"))
    if "foto_detail" not in kolom_ada:
        db.session.execute(text(
            "ALTER TABLE profil_konten ADD COLUMN foto_detail TEXT"))
    db.session.commit()

# ============================================================================
# 10. HOOKS
# ============================================================================
@app.before_request
def muat_pengguna():
    g.pengguna = None
    if request.endpoint == "static":
        return
    if "pid" in session:
        g.pengguna = db.session.get(Pengguna, session["pid"])
        if g.pengguna is None:
            session.clear()


@app.context_processor
def data_umum():
    p = getattr(g, "pengguna", None)
    return {
        "lokasi": LOKASI_KANTOR,
        "lokasi_maps": quote_plus(LOKASI_MAPS_QUERY),
        "pengguna": p,
        "sudah_masuk": p is not None,
        "aktif": ALIAS_TAB.get(request.endpoint, request.endpoint),
        "daftar_kategori": DAFTAR_KATEGORI,
        "url_form_pendaftaran": URL_FORM_PENDAFTARAN,
    }


@app.template_filter("waktu_lalu")
def waktu_lalu(dt):
    detik = max(int((sekarang_wib() - dt).total_seconds()), 0)
    for batas, pembagi, satuan in ((60, 1, "detik"), (3600, 60, "menit"),
                                   (86400, 3600, "jam"),
                                   (2592000, 86400, "hari"),
                                   (31536000, 2592000, "bulan")):
        if detik < batas:
            return f"{max(detik // pembagi, 1)} {satuan} lalu"
    return f"{detik // 31536000} tahun lalu"

# ============================================================================
# 11. DECORATOR OTENTIKASI
# ============================================================================
def wajib_login(fungsi):
    @wraps(fungsi)
    def pembungkus(*args, **kwargs):
        if getattr(g, "pengguna", None) is None:
            flash("Silakan masuk terlebih dahulu.", "galat")
            return redirect(url_for("login", next=request.path))
        return fungsi(*args, **kwargs)
    return pembungkus


def wajib_admin(fungsi):
    @wraps(fungsi)
    @wajib_login
    def pembungkus(*args, **kwargs):
        if not g.pengguna.adalah_admin:
            flash("Halaman ini khusus admin.", "galat")
            return redirect(url_for("beranda"))
        return fungsi(*args, **kwargs)
    return pembungkus


def wajib_developer(fungsi):
    @wraps(fungsi)
    @wajib_login
    def pembungkus(*args, **kwargs):
        if not g.pengguna.adalah_developer:
            flash("Halaman ini khusus Developer.", "galat")
            return redirect(url_for("beranda"))
        return fungsi(*args, **kwargs)
    return pembungkus

# ============================================================================
# 12. ERROR HANDLER
# ============================================================================
@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(413)
@app.errorhandler(429)
@app.errorhandler(500)
def handle_error(e):
    kode = getattr(e, "code", 500)

    if kode == 413:
        flash("Ukuran unggahan terlalu besar (maksimal 50 MB).", "galat")
        target = ("admin" if getattr(g, "pengguna", None) and
                  g.pengguna.adalah_admin else "beranda")
        return redirect(url_for(target))

    if kode == 500:
        db.session.rollback()

    judul, pesan = {
        400: ("Bad Request", "Permintaan tidak valid atau data tidak lengkap."),
        403: ("Akses Ditolak", "Anda tidak memiliki izin untuk halaman ini."),
        404: ("Halaman Tidak Ditemukan",
              "Alamat yang Anda buka tidak ada atau sudah dipindahkan."),
        429: ("Terlalu Banyak Percobaan",
              "Silakan coba lagi dalam beberapa menit."),
        500: ("Terjadi Kesalahan",
              "Maaf, ada gangguan di server. Silakan coba lagi."),
    }.get(kode, ("Kesalahan", "Terjadi kesalahan tak terduga."))

    if request.accept_mimetypes.accept_json and \
       not request.accept_mimetypes.accept_html:
        return {"error": pesan, "kode": kode}, kode

    try:
        return render_template("galat.html", kode=kode,
                               judul=judul, pesan=pesan), kode
    except Exception:
        return f"<h1>{kode} — {judul}</h1><p>{pesan}</p>", kode


@app.errorhandler(CSRFError)
def csrf_gagal(_):
    flash("Sesi formulir sudah kedaluwarsa. Silakan coba lagi.", "galat")
    return redirect(url_for("beranda"))

# ============================================================================
# 13. SECURITY HEADERS
# ============================================================================
@app.after_request
def tambah_header_keamanan(resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    resp.headers.setdefault("Permissions-Policy",
                           "geolocation=(), microphone=(), camera=()")
    resp.headers.setdefault("X-XSS-Protection", "0")
    resp.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; "
        "img-src 'self' data: https:; "
        "style-src 'self' 'unsafe-inline' https://fonts.bunny.net https://cdn.quilljs.com; "
        "font-src 'self' https://fonts.bunny.net data:; "
        "script-src 'self' 'unsafe-inline' https://unpkg.com https://cdn.quilljs.com; "
        "connect-src 'self' https://unpkg.com; "
        "frame-src 'self' https://www.google.com https://maps.google.com https://www.openstreetmap.org; "
        "frame-ancestors 'self'; "
        "base-uri 'self';"
    )
    if os.environ.get("RENDER") or os.environ.get("FLASK_ENV") == "production":
        resp.headers.setdefault("Strict-Transport-Security",
                                "max-age=31536000; includeSubDomains")
    return resp

# ============================================================================
# 14. ROUTE PUBLIK
# ============================================================================
@app.route("/")
def beranda():
    konten_profil = db.session.get(ProfilKonten, 1)
    kategori_filter = (request.args.get("kategori") or "").strip()

    kegiatan = Berita.query.order_by(Berita.dibuat.desc()).limit(6).all()
    headline = Berita.query.order_by(Berita.dibuat.desc()).limit(3).all()

    headline_data = []
    for b in headline:
        headline_data.append({
            "img": foto_url(b.foto) if b.foto else "",
            "badge": (b.kategori_list[0] if b.kategori_list else "Headline").upper(),
            "judul": b.judul,
            "link": url_for("detail", id=b.id),
        })

    query_kat = Berita.query.order_by(Berita.dibuat.desc())
    if kategori_filter:
        query_kat = filter_kategori(query_kat, Berita.kategori, kategori_filter)
    berita_kategori = query_kat.limit(12).all()

    jumlah_kategori = {
        k: filter_kategori(Berita.query, Berita.kategori, k).count()
        for k in DAFTAR_KATEGORI
    }

    return render_template(
        "beranda.html",
        kegiatan=kegiatan,
        headline=headline,
        headline_data=headline_data,
        berita_kategori=berita_kategori,
        kategori_filter=kategori_filter,
        jumlah_kategori=jumlah_kategori,
        konten_profil=konten_profil,
    )


@app.route("/berita/<int:id>")
def detail(id):
    b = db.get_or_404(Berita, id)
    terbaru = Berita.query.order_by(Berita.dibuat.desc()).limit(4).all()
    populer = Berita.query.order_by(Berita.dibuat.asc()).limit(4).all()

    if b.kategori_list:
        rekomendasi = Berita.query.filter(
            Berita.kategori.contains(b.kategori_list[0]),
            Berita.id != id
        ).limit(3).all()
    else:
        rekomendasi = Berita.query.filter(Berita.id != id).limit(3).all()

    jumlah_kategori = {
        k: Berita.query.filter(Berita.kategori.contains(k)).count()
        for k in DAFTAR_KATEGORI
    }

    return render_template(
        "berita.html",
        b=b,
        terbaru=terbaru,
        populer=populer,
        rekomendasi=rekomendasi,
        jumlah_kategori=jumlah_kategori
    )

@app.route("/profil")
def profil():
    konten_profil = db.session.get(ProfilKonten, 1)
    if konten_profil and konten_profil.isi:
        konten_profil.isi = bersihkan_teks_profil(konten_profil.isi)

    foto_detail = ambil_foto_detail(konten_profil)

    foto_atas = [x["file"] for x in foto_detail if x["posisi"] == "atas"]
    foto_tengah = [x["file"] for x in foto_detail if x["posisi"] == "tengah"]
    foto_bawah = [x["file"] for x in foto_detail if x["posisi"] == "bawah"]

    foto_kegiatan = Berita.query.order_by(Berita.dibuat.desc()).limit(7).all()
    return render_template(
        "profil.html",
        konten_profil=konten_profil,
        foto_atas=foto_atas,
        foto_tengah=foto_tengah,
        foto_bawah=foto_bawah,
        foto_kegiatan=foto_kegiatan,
    )
    
@app.route("/offline")
def offline():
    """Halaman fallback saat offline (dipakai Service Worker)."""
    return render_template("offline.html")

@app.route('/admin/profil/edit', methods=['GET', 'POST'])
@wajib_admin
def admin_profil_edit():
    konten = db.session.get(ProfilKonten, 1)

    if not konten:
        konten = ProfilKonten(
            id=1,
            judul="Sejarah Singkat IPNU & IPPNU",
            isi="",
            posisi_foto="tengah",
        )
        db.session.add(konten)
        db.session.commit()

    if request.method == 'POST':
        isi = bersihkan_teks_profil(request.form.get('isi', '').strip())
        if not isi:
            flash("Konten sejarah tidak boleh kosong.", "galat")
            return redirect(url_for('admin_profil_edit'))
        konten.isi = isi

        # 1) Ambil daftar foto lama yang dikirim dari form + posisinya
        existing_files = request.form.getlist('existing_file')
        existing_posisi = request.form.getlist('existing_posisi')
        existing_hapus = request.form.getlist('hapus_foto')

        daftar_baru = []
        for idx, fname in enumerate(existing_files):
            fname = fname.strip()
            if not fname:
                continue
            if fname in existing_hapus:
                hapus_foto(fname)
                continue
            pos = existing_posisi[idx] if idx < len(existing_posisi) else 'tengah'
            if pos not in ('atas', 'tengah', 'bawah'):
                pos = 'tengah'
            daftar_baru.append({'file': fname, 'posisi': pos})

        # 2) Ambil foto baru yang diunggah + posisi tujuan unggah
        posisi_upload = request.form.get('posisi_upload', 'tengah')
        if posisi_upload not in ('atas', 'tengah', 'bawah'):
            posisi_upload = 'tengah'

        foto_files = request.files.getlist('foto')
        if foto_files:
            try:
                for f in foto_files:
                    if f and f.filename != '':
                        nama = simpan_foto(f)
                        if nama:
                            daftar_baru.append({'file': nama, 'posisi': posisi_upload})
            except Exception as e:
                flash(f"Gagal upload foto: {str(e)}", "galat")
                return redirect(url_for('admin_profil_edit'))

        # 3) Simpan
        simpan_foto_detail(konten, daftar_baru)
        konten.diperbarui_oleh = g.pengguna.username
        db.session.commit()
        flash('Sejarah dan Profil berhasil diperbarui!', 'sukses')
        return redirect(url_for('profil'))

    # GET: siapkan daftar foto untuk ditampilkan di form
    foto_detail = ambil_foto_detail(konten)
    return render_template('form_profil.html', konten=konten, foto_detail=foto_detail)

@app.route("/susunan")
def susunan():
    daftar_pengurus = Pengurus.query.order_by(Pengurus.urutan).all()
    daftar_proker = Proker.query.order_by(Proker.urutan).all()
    return render_template("susunan.html", daftar_pengurus=daftar_pengurus, daftar_proker=daftar_proker)

# --- ADMIN: KELOLA PENGURUS ---
@app.route("/admin/susunan")
@wajib_admin
def admin_susunan():
    return redirect(url_for("susunan"))


@app.route("/admin/pengurus/tambah", methods=["GET", "POST"])
@wajib_admin
def admin_pengurus_tambah():
    if request.method == "POST":
        nama = request.form.get("nama")
        jabatan = request.form.get("jabatan")
        tipe = request.form.get("tipe")
        organisasi = request.form.get("organisasi", "IPNU")
        foto_file = request.files.get("foto")

        nama_foto = None
        if foto_file and foto_file.filename != '':
            try:
                nama_foto = simpan_foto(foto_file)
            except Exception as e:
                flash(f"Gagal upload foto: {str(e)}", "galat")
                return redirect(url_for("admin_pengurus_tambah"))

        baru = Pengurus(nama=nama, jabatan=jabatan, tipe=tipe, organisasi=organisasi, foto=nama_foto)
        db.session.add(baru)
        db.session.commit()
        flash("Pengurus berhasil ditambahkan.", "sukses")
        return redirect(url_for("susunan"))

    return render_template("form_pengurus.html")


@app.route("/admin/pengurus/ubah/<int:id>", methods=["GET", "POST"])
@wajib_admin
def admin_pengurus_ubah(id):
    p = db.get_or_404(Pengurus, id)
    if request.method == "POST":
        p.nama = request.form.get("nama", "").strip()
        p.jabatan = request.form.get("jabatan", "").strip()
        p.tipe = request.form.get("tipe", p.tipe or "BPH")
        p.organisasi = request.form.get("organisasi", p.organisasi or "IPNU")
        foto_file = request.files.get("foto")
        if foto_file and foto_file.filename != "":
            try:
                nama_foto = simpan_foto(foto_file)
                if nama_foto:
                    if p.foto:
                        hapus_foto(p.foto)
                    p.foto = nama_foto
            except Exception as e:
                flash(f"Gagal upload foto: {str(e)}", "galat")
                return redirect(url_for("admin_pengurus_ubah", id=p.id))
        db.session.commit()
        flash("Data pengurus berhasil diperbarui.", "sukses")
        return redirect(url_for("susunan"))
    return render_template("form_pengurus.html", pengurus=p)


@app.route("/admin/pengurus/hapus/<int:id>", methods=["POST"])
@wajib_admin
def admin_pengurus_hapus(id):
    p = db.get_or_404(Pengurus, id)
    hapus_foto(p.foto)
    db.session.delete(p)
    db.session.commit()
    flash("Pengurus berhasil dihapus.", "sukses")
    return redirect(url_for("susunan"))

# --- ADMIN: KELOLA PROKER ---
@app.route("/admin/proker/tambah", methods=["GET", "POST"])
@wajib_admin
def admin_proker_tambah():
    if request.method == "POST":
        divisi = request.form.get("divisi")
        isi = request.form.get("isi")
        organisasi = "Bersama"
        baru = Proker(divisi=divisi, isi=isi, organisasi=organisasi)
        db.session.add(baru)
        db.session.commit()
        flash("Program Kerja berhasil ditambahkan.", "sukses")
        return redirect(url_for("susunan"))
    return render_template("form_proker.html")


@app.route("/admin/proker/ubah/<int:id>", methods=["GET", "POST"])
@wajib_admin
def admin_proker_ubah(id):
    pr = db.get_or_404(Proker, id)
    if request.method == "POST":
        pr.divisi = request.form.get("divisi", "").strip()
        pr.isi = request.form.get("isi", "").strip()
        if not pr.divisi or not pr.isi:
            flash("Divisi dan poin program kerja wajib diisi.", "galat")
        else:
            db.session.commit()
            flash("Program kerja berhasil diperbarui.", "sukses")
            return redirect(url_for("susunan"))
    return render_template("form_proker.html", proker=pr)


@app.route("/admin/proker/hapus/<int:id>", methods=["POST"])
@wajib_admin
def admin_proker_hapus(id):
    p = db.get_or_404(Proker, id)
    db.session.delete(p)
    db.session.commit()
    flash("Program Kerja berhasil dihapus.", "sukses")
    return redirect(url_for("susunan"))


@app.route("/foto")
def foto():
    daftar_album = Album.query.options(selectinload(Album.fotos)).order_by(Album.tanggal.desc()).all()
    return render_template("foto.html", daftar_album=daftar_album)


@app.route("/galeri/<int:id>")
def galeri_detail(id):
    album = db.get_or_404(Album, id)
    return render_template("galeri_detail.html", album=album)

# --- FITUR UPLOAD GALERI (Khusus Admin) ---
@app.route("/admin/galeri/tambah", methods=["GET", "POST"])
@wajib_admin
def admin_galeri_tambah():
    if request.method == "POST":
        judul_album = request.form.get("judul_album", "").strip()
        deskripsi = request.form.get("deskripsi", "").strip()
        judul_foto = request.form.get("judul_foto", "").strip()
        file_foto = request.files.get("file_foto")

        if not judul_album or not judul_foto or not file_foto:
            flash("Semua kolom wajib diisi!", "galat")
            return redirect(url_for("admin_galeri_tambah"))

        try:
            nama_foto = simpan_foto(file_foto)

            album = Album.query.filter_by(judul=judul_album).first()
            if not album:
                album = Album(judul=judul_album, deskripsi=deskripsi)
                db.session.add(album)
                db.session.commit()
            elif deskripsi:
                album.deskripsi = deskripsi
                db.session.commit()

            foto_baru = Foto(album_id=album.id, judul=judul_foto, file_foto=nama_foto)
            db.session.add(foto_baru)
            db.session.commit()

            flash("Foto kegiatan berhasil diunggah!", "sukses")
            return redirect(url_for("foto"))

        except Exception as e:
            db.session.rollback()
            flash(f"Gagal mengunggah: {str(e)}", "galat")

    daftar_album = Album.query.order_by(Album.judul.asc()).all()
    return render_template(
        "form_galeri.html",
        daftar_album=daftar_album,
        default_album=request.args.get("album", ""),
        default_deskripsi=request.args.get("deskripsi", ""),
    )


@app.route("/admin/galeri/ubah/<int:id>", methods=["GET", "POST"])
@wajib_admin
def admin_galeri_ubah(id):
    f = db.get_or_404(Foto, id)
    if request.method == "POST":
        judul_foto = request.form.get("judul_foto", "").strip()
        judul_album = request.form.get("judul_album", "").strip()
        deskripsi = request.form.get("deskripsi", "").strip()

        if judul_foto:
            f.judul = judul_foto

        if judul_album:
            album = Album.query.filter_by(judul=judul_album).first()
            if not album:
                album = Album(judul=judul_album, deskripsi=deskripsi)
                db.session.add(album)
                db.session.flush()
            elif deskripsi:
                album.deskripsi = deskripsi
            f.album_id = album.id

        file_foto = request.files.get("file_foto")
        if file_foto and file_foto.filename != "":
            try:
                nama_foto = simpan_foto(file_foto)
                if nama_foto:
                    if f.file_foto:
                        hapus_foto(f.file_foto)
                    f.file_foto = nama_foto
            except Exception as e:
                flash(f"Gagal upload foto: {str(e)}", "galat")
                return redirect(url_for("admin_galeri_ubah", id=f.id))

        db.session.commit()
        flash("Foto kegiatan berhasil diperbarui.", "sukses")
        return redirect(url_for("foto"))

    daftar_album = Album.query.order_by(Album.judul.asc()).all()
    return render_template("form_galeri.html", foto=f, daftar_album=daftar_album)


@app.route("/admin/galeri/hapus/<int:id>", methods=["POST"])
@wajib_admin
def admin_galeri_hapus(id):
    f = db.get_or_404(Foto, id)
    album_id = f.album_id
    hapus_foto(f.file_foto)
    db.session.delete(f)
    db.session.commit()

    # Jika album jadi kosong, hapus albumnya
    album = db.session.get(Album, album_id)
    if album and len(album.fotos) == 0:
        db.session.delete(album)
        db.session.commit()

    flash("Foto kegiatan berhasil dihapus.", "sukses")
    return redirect(url_for("foto"))


@app.route("/admin/galeri/album/hapus/<int:id>", methods=["POST"])
@wajib_admin
def admin_galeri_album_hapus(id):
    album = db.get_or_404(Album, id)
    for f in album.fotos:
        hapus_foto(f.file_foto)
    db.session.delete(album)
    db.session.commit()
    flash("Album beserta seluruh fotonya berhasil dihapus.", "sukses")
    return redirect(url_for("foto"))

# ============================================================================
# ROUTE PENCARIAN
# ============================================================================
@app.route("/cari")
def cari():
    q = (request.args.get("q") or "").strip()
    page = _to_int(request.args.get("page"), 1)
    per_page = 12

    if not q or len(q) < 2:
        return render_template("cari.html", q=q, hasil=[],
                               total=0, page=1, total_pages=1)

    ql = f"%{q}%"
    hasil = []

    # Berita
    for b in Berita.query.filter(
        db.or_(Berita.judul.ilike(ql), Berita.deskripsi.ilike(ql))
    ).order_by(Berita.dibuat.desc()).limit(30).all():
        hasil.append({
            "tipe": "Berita",
            "badge": b.kategori_list[0] if b.kategori_list else "Berita",
            "judul": b.judul,
            "ringkas": b.ringkas,
            "foto": foto_url(b.foto) if b.foto else None,
            "tanggal": b.dibuat,
            "url": url_for("detail", id=b.id),
        })

    # Buku (published)
    for b in Buku.query.filter(Buku.status == "published").filter(
        db.or_(Buku.judul.ilike(ql), Buku.penulis.ilike(ql),
               Buku.deskripsi.ilike(ql))
    ).order_by(Buku.dibuat.desc()).limit(20).all():
        hasil.append({
            "tipe": "Buku",
            "badge": b.kategori or "Buku",
            "judul": b.judul,
            "ringkas": (b.deskripsi or "")[:140],
            "foto": foto_url(b.cover) if b.cover else None,
            "tanggal": b.dibuat,
            "url": url_for("detail_buku", id=b.id),
        })

    # Tutorial
    for t in Tutorial.query.filter(
        db.or_(Tutorial.judul.ilike(ql), Tutorial.isi.ilike(ql))
    ).order_by(Tutorial.tanggal.desc()).limit(20).all():
        hasil.append({
            "tipe": "Tutorial",
            "badge": "Panduan",
            "judul": t.judul,
            "ringkas": (t.isi or "")[:140],
            "foto": foto_url(t.gambar) if t.gambar else None,
            "tanggal": t.tanggal,
            "url": url_for("detail_tutorial", id=t.id),
        })

    # FAQ
    for f in FAQ.query.filter(
        db.or_(FAQ.pertanyaan.ilike(ql), FAQ.jawaban.ilike(ql))
    ).limit(20).all():
        hasil.append({
            "tipe": "FAQ",
            "badge": "FAQ",
            "judul": f.pertanyaan,
            "ringkas": (f.jawaban or "")[:140],
            "foto": None,
            "tanggal": None,
            "url": url_for("faq") + f"#faq-{f.id}",
        })

    # Administrasi
    for d in Administrasi.query.filter(
        db.or_(Administrasi.judul.ilike(ql), Administrasi.deskripsi.ilike(ql))
    ).order_by(Administrasi.tanggal.desc()).limit(20).all():
        hasil.append({
            "tipe": "Dokumen",
            "badge": "PDF",
            "judul": d.judul,
            "ringkas": (d.deskripsi or "")[:140],
            "foto": None,
            "tanggal": d.tanggal,
            "url": url_for("administrasi"),
        })

    # Alumni
    for a in Alumni.query.filter(
        db.or_(Alumni.nama.ilike(ql), Alumni.asal.ilike(ql))
    ).order_by(Alumni.periode.desc()).limit(20).all():
        hasil.append({
            "tipe": "Alumni",
            "badge": a.periode or "Alumni",
            "judul": a.nama,
            "ringkas": a.asal or "",
            "foto": None,
            "tanggal": None,
            "url": url_for("alumni"),
        })

    total = len(hasil)
    total_pages = max(1, (total + per_page - 1) // per_page) if total else 1
    page = min(page, total_pages)
    start = (page - 1) * per_page
    items = hasil[start:start + per_page]

    return render_template(
        "cari.html",
        q=q,
        hasil=items,
        total=total,
        page=page,
        total_pages=total_pages,
    )

@app.route("/administrasi")
def administrasi():
    daftar_dokumen = Administrasi.query.order_by(Administrasi.tanggal.desc()).all()
    return render_template("administrasi.html", daftar_dokumen=daftar_dokumen)


@app.route("/admin/administrasi/tambah", methods=["GET", "POST"])
@wajib_admin
def admin_administrasi_tambah():
    if request.method == "POST":
        judul = request.form.get("judul", "").strip()
        deskripsi = request.form.get("deskripsi", "").strip()
        file_pdf = request.files.get("file_pdf")

        if not judul:
            flash("Judul wajib diisi.", "galat")
            return redirect(url_for("admin_administrasi_tambah"))
        if not file_pdf or file_pdf.filename == "":
            flash("File PDF wajib diunggah!", "galat")
            return redirect(url_for("admin_administrasi_tambah"))

        try:
            stored_path = simpan_pdf(file_pdf, subfolder="administrasi", max_size_mb=20)
        except ValueError as e:
            flash(str(e), "galat")
            return redirect(url_for("admin_administrasi_tambah"))

        db.session.add(Administrasi(judul=judul, deskripsi=deskripsi, file_pdf=stored_path))
        db.session.commit()
        flash("Dokumen berhasil ditambahkan.", "sukses")
        return redirect(url_for("administrasi"))
    return render_template("form_administrasi.html")

@app.route("/admin/administrasi/ubah/<int:id>", methods=["GET", "POST"])
@wajib_admin
def admin_administrasi_ubah(id):
    dok = db.get_or_404(Administrasi, id)
    if request.method == "POST":
        judul = request.form.get("judul", "").strip()
        deskripsi = request.form.get("deskripsi", "").strip()
        if not judul:
            flash("Judul wajib diisi.", "galat")
            return redirect(url_for("admin_administrasi_ubah", id=dok.id))

        dok.judul = judul
        dok.deskripsi = deskripsi

        file_pdf = request.files.get("file_pdf")
        if file_pdf and file_pdf.filename != "":
            try:
                stored_path = simpan_pdf(file_pdf, subfolder="administrasi", max_size_mb=20)
            except ValueError as e:
                flash(str(e), "galat")
                return redirect(url_for("admin_administrasi_ubah", id=dok.id))
            if dok.file_pdf:
                hapus_pdf(dok.file_pdf, subfolder="administrasi")
            dok.file_pdf = stored_path

        db.session.commit()
        flash("Dokumen berhasil diperbarui.", "sukses")
        return redirect(url_for("administrasi"))
    return render_template("form_administrasi.html", dokumen=dok)

@app.route("/admin/administrasi/hapus/<int:id>", methods=["POST"])
@wajib_admin
def admin_administrasi_hapus(id):
    dok = db.get_or_404(Administrasi, id)
    if dok.file_pdf:
        hapus_pdf(dok.file_pdf, subfolder="administrasi")
    db.session.delete(dok)
    db.session.commit()
    flash("Dokumen berhasil dihapus.", "sukses")
    return redirect(url_for("administrasi"))

@app.route("/baca/dokumen/<int:id>")
def baca_dokumen(id):
    """Serve PDF inline untuk dibaca di browser."""
    dok = db.get_or_404(Administrasi, id)
    if not dok.file_pdf:
        abort(404)
    data = ambil_pdf_bytes(dok.file_pdf, subfolder="administrasi")
    if data is None:
        abort(404)
    return send_file(io.BytesIO(data), mimetype="application/pdf")

@app.route("/kategori")
def kategori():
    jumlah_kategori = {
        k: filter_kategori(Berita.query, Berita.kategori, k).count()
        for k in DAFTAR_KATEGORI
    }
    total_berita = Berita.query.count()
    total_lainnya = Berita.query.filter(
        ~Berita.kategori.in_(DAFTAR_KATEGORI)
    ).count()
    return render_template(
        "kategori.html",
        jumlah_kategori=jumlah_kategori,
        total_berita=total_berita,
        total_lainnya=total_lainnya,
    )


@app.route("/alumni")
def alumni():
    daftar_alumni = Alumni.query.order_by(Alumni.periode.desc(), Alumni.nama.asc()).all()
    return render_template("alumni.html", daftar_alumni=daftar_alumni)

# ============================================================================
# 15. PENDAFTARAN PENGURUS
# ============================================================================
@app.route("/pendaftaran", methods=["GET", "POST"])
def pendaftaran():
    if request.method == "POST":
        nama = (request.form.get("nama_lengkap") or "").strip()
        wa = (request.form.get("nomor_wa") or "").strip()
        dusun = (request.form.get("dusun") or "").strip()
        umur_raw = (request.form.get("umur") or "").strip()

        try:
            umur = int(umur_raw)
        except (TypeError, ValueError):
            umur = 0

        if not nama or not wa or not dusun or umur <= 0:
            flash("Lengkapi nama, WhatsApp, dusun, dan umur dengan benar.", "galat")
            return render_template("form_pendaftaran.html", data=request.form), 400

        db.session.add(PendaftarPengurus(
            nama_lengkap=nama,
            nomor_wa=wa,
            dusun=dusun,
            umur=umur,
        ))
        db.session.commit()
        flash("Pendaftaran berhasil dikirim. Pengurus akan menghubungi Anda via WhatsApp.", "sukses")
        return redirect(url_for("pendaftaran"))

    return render_template("form_pendaftaran.html", data={})


@app.route("/unduh/dokumen/<int:id>")
def unduh_dokumen(id):
    dok = db.get_or_404(Administrasi, id)
    if not dok.file_pdf:
        abort(404)
    data = download_pdf(dok.file_pdf)
    if data is None:
        abort(404)
    # Gunakan BytesIO agar Flask bisa mengirim file dari memori
    import io
    return send_file(
        io.BytesIO(data),
        as_attachment=True,
        download_name=f"{dok.judul}.pdf",
        mimetype="application/pdf",
    )

# ============================================================================
# 16. AUTH — LOGIN, DAFTAR, LOGOUT, AKUN
# ============================================================================
def masuk_sebagai(pengguna, ingat=False):
    session.clear()
    session["pid"] = pengguna.id
    session.permanent = bool(ingat)

# from flask_limiter import Limiter
# from flask_limiter.util import get_remote_address
# limiter = Limiter(...)
@app.route("/login", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
@limiter.limit("30 per minute", methods=["GET"])
def login():
    if getattr(g, "pengguna", None):
        return redirect(url_for("akun"))

    data = {"identitas": ""}

    if request.method == "POST":
        data["identitas"] = (request.form.get("identitas") or "").strip().lower()
        password = request.form.get("password") or ""
        ingat = bool(request.form.get("ingat"))

        if login_diblokir():
            menit = app.config.get("LOGIN_WINDOW_SEC", 900) // 60
            flash(f"Terlalu banyak percobaan masuk. Coba lagi setelah "
                  f"{menit} menit.", "galat")
            return render_template("masuk.html", mode="masuk",
                                   data=data), 429

        if not data["identitas"] or not password:
            flash("Isi identitas dan kata sandi.", "galat")
            return render_template("masuk.html", mode="masuk",
                                   data=data), 400

        user = cari_user_by_identitas(data["identitas"])

        sah = check_password_hash(
            user.password_hash if user else HASH_PURA, password)

        if user and sah:
            reset_login_gagal()
            masuk_sebagai(user, ingat=ingat)
            flash(f"Selamat datang, {user.nama_lengkap}.", "sukses")

            nxt = request.args.get("next") or request.form.get("next") or ""
            if (not nxt.startswith("/") or nxt.startswith("//")
                    or "\\" in nxt):
                nxt = url_for("beranda")
            return redirect(nxt)

        catat_login_gagal()
        flash("Nama pengguna/email atau kata sandi salah.", "galat")
        return render_template("masuk.html", mode="masuk",
                               data=data), 401

    return render_template("masuk.html", mode="masuk", data=data)


@app.route("/daftar", methods=["GET", "POST"])
def daftar():
    if getattr(g, "pengguna", None):
        return redirect(url_for("akun"))

    data = {"nama_lengkap": "", "username": "", "email": ""}
    errors = {}

    if request.method == "POST":
        data = {
            "nama_lengkap": (request.form.get("nama_lengkap") or "").strip(),
            "username": (request.form.get("username") or "").strip().lower(),
            "email": (request.form.get("email") or "").strip().lower(),
            "password": request.form.get("password") or "",
            "ulang": request.form.get("ulang") or "",
        }
        errors = validasi_daftar(data)

        if "username" not in errors and user_username_ada(data["username"]):
            errors["username"] = "Username sudah dipakai."
        if "email" not in errors and user_email_ada(data["email"]):
            errors["email"] = "Email sudah terdaftar."

        if not errors:
            try:
                user = simpan_user_baru(
                    nama_lengkap=data["nama_lengkap"],
                    username=data["username"],
                    email=data["email"],
                    password_hash=hash_password(data["password"]),
                )
            except IntegrityError:
                db.session.rollback()
                flash("Username atau email sudah terpakai.", "galat")
                return render_template("masuk.html", mode="daftar",
                                       data=data, errors={}), 409

            masuk_sebagai(user, ingat=False)
            flash("Akun berhasil dibuat. Selamat bergabung!", "sukses")
            return redirect(url_for("beranda"))

        return render_template("masuk.html", mode="daftar",
                               data=data, errors=errors), 400

    return render_template("masuk.html", mode="daftar", data=data, errors={})

# ============================================================================
# 16b. RESET PASSWORD
# ============================================================================
@app.route("/lupa-sandi", methods=["GET", "POST"])
def lupa_sandi():
    if getattr(g, "pengguna", None):
        return redirect(url_for("akun"))

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        user = Pengguna.query.filter_by(email=email).first()

        if user:
            token_str = secrets.token_urlsafe(32)
            token_hash = _hash_token(token_str)
            masa_berlaku = sekarang_wib() + app.config["RESET_TOKEN_EXPIRY"]

            try:
                db.session.add(ResetToken(
                    user_id=user.id,
                    token=token_hash,
                    kedaluwarsa=masa_berlaku,
                ))
                db.session.commit()

                link = url_for("atur_ulang_sandi", token=token_str, _external=True)
                kirim_email_reset(email, link)
            except Exception as e:
                db.session.rollback()
                app.logger.error(f"Gagal membuat token reset: {e}")
                flash("Terjadi kesalahan sistem. Silakan coba lagi.", "galat")
                return render_template("lupa_sandi.html", data=request.form), 500

        flash("Jika email Anda terdaftar, tautan atur ulang kata sandi telah dikirim. Silakan periksa kotak masuk (dan folder spam).", "sukses")
        return redirect(url_for("login"))

    return render_template("lupa_sandi.html", data={})


@app.route("/atur-ulang-sandi/<token>", methods=["GET", "POST"])
def atur_ulang_sandi(token):
    if getattr(g, "pengguna", None):
        return redirect(url_for("akun"))

    token_hash = _hash_token(token)
    token_db = ResetToken.query.filter_by(token=token_hash, dipakai=False).first()

    if not token_db or token_db.kedaluwarsa < sekarang_wib():
        flash("Tautan atur ulang kata sandi tidak valid atau sudah kedaluwarsa.", "galat")
        return redirect(url_for("login"))

    if request.method == "POST":
        sandi_baru = request.form.get("password") or ""
        ulang = request.form.get("ulang") or ""

        if len(sandi_baru) < 8:
            flash("Kata sandi baru minimal 8 karakter.", "galat")
            return render_template("atur_ulang_sandi.html", token=token), 400

        if sandi_baru != ulang:
            flash("Ulangi kata sandi tidak sama.", "galat")
            return render_template("atur_ulang_sandi.html", token=token), 400

        user = db.session.get(Pengguna, token_db.user_id)
        if not user:
            flash("Pengguna tidak ditemukan.", "galat")
            return redirect(url_for("login"))

        try:
            user.password_hash = hash_password(sandi_baru)
            token_db.dipakai = True
            db.session.commit()

            flash("Kata sandi berhasil diubah. Silakan masuk dengan kata sandi baru Anda.", "sukses")
            return redirect(url_for("login"))
        except Exception as e:
            db.session.rollback()
            app.logger.error(f"Gagal reset sandi: {e}")
            flash("Terjadi kesalahan sistem. Silakan coba lagi.", "galat")
            return render_template("atur_ulang_sandi.html", token=token), 500

    return render_template("atur_ulang_sandi.html", token=token)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("Anda telah keluar.", "sukses")
    return redirect(url_for("beranda"))


@app.route("/akun")
@wajib_login
def akun():
    return render_template("akun.html")


@app.route("/akun/ganti-sandi", methods=["POST"])
@wajib_login
def ganti_sandi():
    lama = request.form.get("lama") or ""
    baru = request.form.get("baru") or ""
    ulang = request.form.get("ulang") or ""

    if not check_password_hash(g.pengguna.password_hash, lama):
        flash("Kata sandi lama salah.", "galat")
        return redirect(url_for("akun"))
    if len(baru) < 8:
        flash("Kata sandi baru minimal 8 karakter.", "galat")
        return redirect(url_for("akun"))
    if baru != ulang:
        flash("Ulangi kata sandi tidak sama.", "galat")
        return redirect(url_for("akun"))

    g.pengguna.password_hash = hash_password(baru)
    db.session.commit()
    flash("Kata sandi berhasil diubah.", "sukses")
    return redirect(url_for("akun"))

# ============================================================================
# 17. ADMIN — KELOLA BERITA
# ============================================================================
def baca_formulir():
    judul_mentah = request.form.get("judul", "").strip()
    deskripsi_mentah = request.form.get("deskripsi", "").strip()

    data = {
        "judul": bersihkan_html(judul_mentah),
        "deskripsi": bersihkan_html(deskripsi_mentah),
        "kategori": [k for k in request.form.getlist("kategori") if k in DAFTAR_KATEGORI],
    }

    galat = []
    if not data["judul"]:
        galat.append("Judul wajib diisi.")
    elif len(data["judul"]) > 200:
        galat.append("Judul maksimal 200 karakter.")
    if not data["deskripsi"]:
        galat.append("Deskripsi wajib diisi.")
    if not data["kategori"]:
        data["kategori"] = ["Berita"]

    return data, galat

@app.route("/admin")
@wajib_admin
def admin():
    return redirect(url_for("artikel"))


@app.route("/admin/tambah", methods=["GET", "POST"])
@wajib_admin
def admin_tambah():
    data = {"judul": "", "deskripsi": "", "kategori": ["Berita"]}
    if request.method == "POST":
        data, galat = baca_formulir()
        nama_foto = None
        if not galat:
            try:
                nama_foto = simpan_foto(request.files.get("foto"))
            except ValueError as e:
                galat.append(str(e))
        if not galat:
            db.session.add(Berita(
                judul=data["judul"], deskripsi=data["deskripsi"],
                kategori=",".join(data["kategori"]), foto=nama_foto,
                penulis=g.pengguna.username,
            ))
            db.session.commit()
            flash("Berita berhasil ditambahkan.", "sukses")
            return redirect(url_for("artikel"))
        for pesan in galat:
            flash(pesan, "galat")
    return render_template("form_berita.html", data=data, berita=None)


@app.route("/admin/ubah/<int:id>", methods=["GET", "POST"])
@wajib_admin
def admin_ubah(id):
    b = db.get_or_404(Berita, id)
    data = {"judul": b.judul, "deskripsi": b.deskripsi,
            "kategori": b.kategori_list}
    if request.method == "POST":
        data, galat = baca_formulir()
        foto_baru = foto_lama = None
        if not galat:
            try:
                foto_baru = simpan_foto(request.files.get("foto"))
            except ValueError as e:
                galat.append(str(e))
        if not galat:
            b.judul, b.deskripsi = data["judul"], data["deskripsi"]
            b.kategori = ",".join(data["kategori"])
            if foto_baru:
                foto_lama = b.foto
                b.foto = foto_baru
            db.session.commit()
            hapus_foto(foto_lama)
            flash("Perubahan disimpan.", "sukses")
            return redirect(url_for("detail", id=b.id))
        for pesan in galat:
            flash(pesan, "galat")
    return render_template("form_berita.html", data=data, berita=b)


@app.route("/admin/hapus/<int:id>", methods=["POST"])
@wajib_admin
def admin_hapus(id):
    b = db.get_or_404(Berita, id)
    foto_lama = b.foto
    db.session.delete(b)
    db.session.commit()
    hapus_foto(foto_lama)
    flash("Berita dihapus.", "sukses")
    return redirect(url_for("artikel"))

# ============================================================================
# 18. ROUTE BUKU & ARTIKEL
# ============================================================================
@app.route("/buku")
def buku():
    daftar_buku = (Buku.query
                   .filter_by(status="published")
                   .order_by(Buku.dibuat.desc())
                   .all())

    q = (request.args.get("q") or "").strip()
    if q:
        daftar_buku = [
            b for b in daftar_buku
            if q.lower() in b.judul.lower()
            or q.lower() in b.penulis.lower()
        ]

    return render_template("buku.html", daftar_buku=daftar_buku, q=q)


@app.route('/buku/<int:id>')
def detail_buku(id):
    b = Buku.query.get_or_404(id)

    if b.status != "published":
        if not (getattr(g, "pengguna", None) and g.pengguna.adalah_admin):
            abort(404)

    if hasattr(b, 'views'):
        b.views += 1
        db.session.commit()

    return render_template('detail_buku.html', b=b)


@app.route("/artikel")
def artikel():
    q = (request.args.get("q") or "").strip()
    kategori_filter = (request.args.get("kategori") or "").strip()
    page = _to_int(request.args.get("page"), 1)
    per_page = 5

    query = Berita.query.order_by(Berita.dibuat.desc())

    if q:
        query = query.filter(Berita.judul.ilike(f"%{q}%"))

    if kategori_filter:
        query = filter_kategori(query, Berita.kategori, kategori_filter)

    data = paginasi_query(query, page, per_page)

    terbaru = Berita.query.order_by(Berita.dibuat.desc()).limit(3).all()
    jumlah_kategori = {
        k: filter_kategori(Berita.query, Berita.kategori, k).count()
        for k in DAFTAR_KATEGORI
    }

    return render_template(
        "artikel.html",
        artikel=data["items"],
        q=q,
        kategori_filter=kategori_filter,
        page=data["page"],
        total_pages=data["total_pages"],
        terbaru=terbaru,
        jumlah_kategori=jumlah_kategori
    )

@app.route("/visi-misi")
def visi_misi():
    vm = db.session.get(VisiMisi, 1)
    if not vm:
        vm = VisiMisi(
            id=1,
            visi="Menjadi organisasi pelajar Nahdlatul Ulama yang berkarakter, berprestasi, serta berlandaskan nilai-nilai Ahlussunnah Wal Jama'ah untuk mewujudkan generasi muda yang berilmu, berakhlak, dan berdaya guna bagi agama, bangsa, dan negara.",
            misi="Menanamkan nilai keislaman, keindonesiaan, dan ke-NU-an pada setiap kader.\nMeningkatkan kualitas intelektual dan spiritual pelajar melalui pendidikan, pelatihan, dan dakwah.\nMengembangkan potensi, bakat, dan kreativitas pelajar dalam bidang akademik maupun non-akademik.\nMenjadi wadah perjuangan pelajar untuk membentuk solidaritas, kebersamaan, dan kepedulian sosial.\nMendorong kader agar siap berkontribusi di masyarakat dan menjaga tradisi Islam Ahlussunnah Wal Jama'ah."
        )
        db.session.add(vm)
        db.session.commit()

    return render_template("visi_misi.html", vm=vm)


@app.route('/admin/visi-misi/edit', methods=['GET', 'POST'])
@wajib_admin
def admin_visi_misi_edit():
    vm = db.session.get(VisiMisi, 1)
    if not vm:
        vm = VisiMisi(id=1, visi="", misi="")
        db.session.add(vm)
        db.session.commit()

    if request.method == 'POST':
        vm.visi = request.form.get('visi', '').strip()
        vm.misi = request.form.get('misi', '').strip()
        db.session.commit()
        flash('Visi & Misi berhasil diperbarui!', 'sukses')
        return redirect(url_for('visi_misi'))

    return render_template('form_visi_misi.html', vm=vm)

# --- ADMIN: ALUMNI ---
@app.route("/admin/alumni")
@wajib_admin
def admin_alumni():
    return redirect(url_for("alumni"))


@app.route("/admin/alumni/tambah", methods=["GET", "POST"])
@wajib_admin
def admin_alumni_tambah():
    if request.method == "POST":
        nama = request.form.get("nama", "").strip()
        asal = request.form.get("asal", "").strip()
        no_hp = request.form.get("no_hp", "").strip()
        periode = request.form.get("periode", "").strip()
        tahun = request.form.get("tahun", "").strip()

        if not nama or not periode:
            flash("Nama dan Periode wajib diisi.", "galat")
        else:
            baru = Alumni(nama=nama, asal=asal, no_hp=no_hp, periode=periode, tahun=tahun)
            db.session.add(baru)
            db.session.commit()
            flash("Data alumni berhasil ditambahkan.", "sukses")
            return redirect(url_for("alumni"))

    return render_template("form_alumni.html")


@app.route("/admin/alumni/ubah/<int:id>", methods=["GET", "POST"])
@wajib_admin
def admin_alumni_ubah(id):
    a = db.get_or_404(Alumni, id)
    if request.method == "POST":
        a.nama = request.form.get("nama", "").strip()
        a.asal = request.form.get("asal", "").strip()
        a.no_hp = request.form.get("no_hp", "").strip()
        a.periode = request.form.get("periode", "").strip()
        a.tahun = request.form.get("tahun", "").strip()
        if not a.nama or not a.periode:
            flash("Nama dan Periode wajib diisi.", "galat")
        else:
            db.session.commit()
            flash("Data alumni berhasil diperbarui.", "sukses")
            return redirect(url_for("alumni"))
    return render_template("form_alumni.html", alumni=a)


@app.route("/admin/alumni/hapus/<int:id>", methods=["POST"])
@wajib_admin
def admin_alumni_hapus(id):
    a = db.get_or_404(Alumni, id)
    db.session.delete(a)
    db.session.commit()
    flash("Data alumni berhasil dihapus.", "sukses")
    return redirect(url_for("alumni"))

# --- PUBLIK & ADMIN: TUTORIAL ---
@app.route("/tutorial")
def tutorial():
    daftar_tutorial = Tutorial.query.order_by(Tutorial.tanggal.desc()).all()
    return render_template("tutorial.html", daftar_tutorial=daftar_tutorial)


@app.route("/tutorial/<int:id>")
def detail_tutorial(id):
    t = db.get_or_404(Tutorial, id)
    return render_template("detail_tutorial.html", t=t)


@app.route("/admin/tutorial")
@wajib_admin
def admin_tutorial():
    return redirect(url_for("tutorial"))


@app.route("/admin/tutorial/tambah", methods=["GET", "POST"])
@wajib_admin
def admin_tutorial_tambah():
    if request.method == "POST":
        judul = request.form.get("judul", "").strip()
        isi = request.form.get("isi", "").strip()
        gambar_file = request.files.get("gambar")

        nama_gambar = None
        if gambar_file and gambar_file.filename != '':
            try:
                nama_gambar = simpan_foto(gambar_file)
            except Exception as e:
                flash(f"Gagal upload gambar: {str(e)}", "galat")
                return redirect(url_for("admin_tutorial_tambah"))

        if not judul or not isi:
            flash("Judul dan isi wajib diisi.", "galat")
        else:
            baru = Tutorial(judul=judul, isi=isi, gambar=nama_gambar, penulis=g.pengguna.nama_lengkap)
            db.session.add(baru)
            db.session.commit()
            flash("Tutorial berhasil ditambahkan.", "sukses")
            return redirect(url_for("tutorial"))

    return render_template("form_tutorial.html")


@app.route("/admin/tutorial/ubah/<int:id>", methods=["GET", "POST"])
@wajib_admin
def admin_tutorial_ubah(id):
    t = db.get_or_404(Tutorial, id)
    if request.method == "POST":
        t.judul = request.form.get("judul", "").strip()
        t.isi = request.form.get("isi", "").strip()
        gambar_file = request.files.get("gambar")
        if gambar_file and gambar_file.filename != "":
            try:
                nama_gambar = simpan_foto(gambar_file)
                if nama_gambar:
                    if t.gambar:
                        hapus_foto(t.gambar)
                    t.gambar = nama_gambar
            except Exception as e:
                flash(f"Gagal upload gambar: {str(e)}", "galat")
                return redirect(url_for("admin_tutorial_ubah", id=t.id))
        if not t.judul or not t.isi:
            flash("Judul dan isi wajib diisi.", "galat")
        else:
            db.session.commit()
            flash("Tutorial berhasil diperbarui.", "sukses")
            return redirect(url_for("tutorial"))
    return render_template("form_tutorial.html", tutorial=t)


@app.route("/admin/tutorial/hapus/<int:id>", methods=["POST"])
@wajib_admin
def admin_tutorial_hapus(id):
    t = db.get_or_404(Tutorial, id)
    if t.gambar:
        hapus_foto(t.gambar)
    db.session.delete(t)
    db.session.commit()
    flash("Tutorial berhasil dihapus.", "sukses")
    return redirect(url_for("tutorial"))


@app.route("/admin/upload-gambar-konten", methods=["POST"])
@wajib_admin
def upload_gambar_konten():
    file = request.files.get("gambar")
    if not file or file.filename == '':
        return jsonify({"error": "Tidak ada file"}), 400
    try:
        nama_file = simpan_foto(file)
        return jsonify({"url": nama_file})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# --- PUBLIK & ADMIN: FAQ ---
@app.route("/faq")
def faq():
    daftar_faq = FAQ.query.all()
    return render_template("faq.html", daftar_faq=daftar_faq)


@app.route("/admin/faq")
@wajib_admin
def admin_faq():
    return redirect(url_for("faq"))


@app.route("/admin/faq/tambah", methods=["GET", "POST"])
@wajib_admin
def admin_faq_tambah():
    if request.method == "POST":
        pertanyaan = request.form.get("pertanyaan", "").strip()
        jawaban = request.form.get("jawaban", "").strip()

        if not pertanyaan or not jawaban:
            flash("Pertanyaan dan jawaban wajib diisi.", "galat")
        else:
            baru = FAQ(pertanyaan=pertanyaan, jawaban=jawaban)
            db.session.add(baru)
            db.session.commit()
            flash("FAQ berhasil ditambahkan.", "sukses")
            return redirect(url_for("faq"))

    return render_template("form_faq.html")


@app.route("/admin/faq/ubah/<int:id>", methods=["GET", "POST"])
@wajib_admin
def admin_faq_ubah(id):
    f = db.get_or_404(FAQ, id)
    if request.method == "POST":
        f.pertanyaan = request.form.get("pertanyaan", "").strip()
        f.jawaban = request.form.get("jawaban", "").strip()
        if not f.pertanyaan or not f.jawaban:
            flash("Pertanyaan dan jawaban wajib diisi.", "galat")
        else:
            db.session.commit()
            flash("FAQ berhasil diperbarui.", "sukses")
            return redirect(url_for("faq"))
    return render_template("form_faq.html", faq=f)


@app.route("/admin/faq/hapus/<int:id>", methods=["POST"])
@wajib_admin
def admin_faq_hapus(id):
    f = db.get_or_404(FAQ, id)
    db.session.delete(f)
    db.session.commit()
    flash("FAQ berhasil dihapus.", "sukses")
    return redirect(url_for("faq"))

# ============================================================================
# ADMIN — KELOLA BUKU
# ============================================================================
@app.route("/admin/buku")
@wajib_admin
def admin_buku():
    return redirect(url_for("buku"))

@app.route("/admin/buku/tambah", methods=["GET", "POST"])
@wajib_admin
def admin_buku_tambah():
    if request.method == "POST":
        judul = request.form.get("judul", "").strip()
        penulis = request.form.get("penulis", "").strip()
        penerbit = request.form.get("penerbit", "").strip()
        kategori = request.form.get("kategori", "Umum").strip()
        tahun = request.form.get("tahun", "").strip()
        halaman = request.form.get("halaman", "").strip()
        deskripsi = request.form.get("deskripsi", "").strip()

        status = request.form.get("status", "published")
        if status not in ("draft", "published"):
            status = "published"

        if not judul or not penulis:
            flash("Judul dan Penulis wajib diisi.", "galat")
            return redirect(url_for("admin_buku_tambah"))

        nama_cover = None
        cover_file = request.files.get("cover_file")
        if cover_file and cover_file.filename != "":
            try:
                nama_cover = simpan_foto(cover_file)
            except Exception as e:
                flash(f"Gagal upload cover: {str(e)}", "galat")
                return redirect(url_for("admin_buku_tambah"))

        stored_pdf = None
        file_pdf = request.files.get("file_pdf")
        if file_pdf and file_pdf.filename != "":
            try:
                stored_pdf = simpan_pdf(file_pdf, subfolder="pdf", max_size_mb=50)
            except ValueError as e:
                flash(str(e), "galat")
                return redirect(url_for("admin_buku_tambah"))

        try:
            halaman_int = int(halaman)
            if not (1 <= halaman_int <= 50000):
                halaman_int = None
        except (ValueError, TypeError):
            halaman_int = None

        buku = Buku(
            judul=judul, penulis=penulis, penerbit=penerbit,
            kategori=kategori, tahun=tahun, halaman=halaman_int,
            deskripsi=deskripsi, cover=nama_cover,
            file_pdf=stored_pdf, status=status,
        )
        db.session.add(buku)
        db.session.commit()
        flash("Buku disimpan sebagai DRAFT." if status == "draft"
              else "Buku berhasil dipublikasikan ke koleksi.", "sukses")
        return redirect(url_for("buku"))
    return render_template("form_buku.html", buku=None)


@app.route("/admin/buku/ubah/<int:id>", methods=["GET", "POST"])
@wajib_admin
def admin_buku_ubah(id):
    b = db.get_or_404(Buku, id)
    if request.method == "POST":
        judul = request.form.get("judul", "").strip()
        penulis = request.form.get("penulis", "").strip()
        penerbit = request.form.get("penerbit", "").strip()
        kategori = request.form.get("kategori", "Umum").strip()
        tahun = request.form.get("tahun", "").strip()
        halaman = request.form.get("halaman", "").strip()
        deskripsi = request.form.get("deskripsi", "").strip()

        status = request.form.get("status", b.status or "published")
        if status not in ("draft", "published"):
            status = "published"

        if not judul or not penulis:
            flash("Judul dan Penulis wajib diisi.", "galat")
            return redirect(url_for("admin_buku_ubah", id=b.id))

        try:
            halaman_int = int(halaman)
            if not (1 <= halaman_int <= 50000):
                halaman_int = None
        except (ValueError, TypeError):
            halaman_int = None

        b.judul = judul
        b.penulis = penulis
        b.penerbit = penerbit
        b.kategori = kategori
        b.tahun = tahun
        b.halaman = halaman_int
        b.deskripsi = deskripsi
        b.status = status

        cover_file = request.files.get("cover_file")
        if cover_file and cover_file.filename != "":
            try:
                nama_cover = simpan_foto(cover_file)
            except Exception as e:
                flash(f"Gagal upload cover: {str(e)}", "galat")
                return redirect(url_for("admin_buku_ubah", id=b.id))
            if nama_cover:
                if b.cover:
                    hapus_foto(b.cover)
                b.cover = nama_cover

        file_pdf = request.files.get("file_pdf")
        if file_pdf and file_pdf.filename != "":
            try:
                stored_pdf = simpan_pdf(file_pdf, subfolder="pdf", max_size_mb=50)
            except ValueError as e:
                flash(str(e), "galat")
                return redirect(url_for("admin_buku_ubah", id=b.id))
            if b.file_pdf:
                hapus_pdf(b.file_pdf, subfolder="pdf")
            b.file_pdf = stored_pdf

        db.session.commit()
        flash("Buku berhasil diperbarui.", "sukses")
        return redirect(url_for("buku"))
    return render_template("form_buku.html", buku=b)


@app.route("/admin/buku/hapus/<int:id>", methods=["POST"])
@wajib_admin
def admin_buku_hapus(id):
    b = db.get_or_404(Buku, id)
    if b.cover:
        hapus_foto(b.cover)
    if b.file_pdf:
        hapus_pdf(b.file_pdf, subfolder="pdf")
    db.session.delete(b)
    db.session.commit()
    flash("Buku berhasil dihapus.", "sukses")
    return redirect(url_for("buku"))


@app.route("/unduh/buku/<int:id>")
def unduh_buku(id):
    b = Buku.query.get_or_404(id)
    if not b.file_pdf:
        abort(404)
    data = ambil_pdf_bytes(b.file_pdf, subfolder="pdf")
    if data is None:
        abort(404)
    return send_file(
        io.BytesIO(data),
        as_attachment=True,
        download_name=f"{b.judul}.pdf",
        mimetype="application/pdf",
    )


@app.route("/baca/buku/<int:id>")
def baca_buku(id):
    """Serve PDF inline untuk dibaca di browser."""
    b = Buku.query.get_or_404(id)
    if not b.file_pdf:
        abort(404)
    data = ambil_pdf_bytes(b.file_pdf, subfolder="pdf")
    if data is None:
        abort(404)
    return send_file(io.BytesIO(data), mimetype="application/pdf")

@app.route("/admin/buku/<int:id>/status", methods=["POST"])
@wajib_admin
def admin_buku_ubah_status(id):
    b = db.get_or_404(Buku, id)
    status_baru = request.form.get("status", "published")
    if status_baru not in ("draft", "published"):
        flash("Status tidak valid.", "galat")
        return redirect(url_for("buku"))

    b.status = status_baru
    db.session.commit()
    flash(f"Status buku \"{b.judul}\" diubah menjadi "
          f"{'DRAFT' if status_baru == 'draft' else 'PUBLISHED'}.", "sukses")
    return redirect(url_for("buku"))

# ============================================================================
# 19. CLI
# ============================================================================
@app.cli.command("buat-staf")
@click.argument("username")
@click.option("--dev", is_flag=True, help="Jadikan akun sebagai Developer (Super Admin).")
def buat_staf(username, dev):
    username = username.strip().lower()
    if not POLA_USERNAME.match(username):
        raise click.ClickException("Nama pengguna 3-30 karakter: huruf kecil, angka, garis bawah.")

    p = Pengguna.query.filter_by(username=username).first()
    if p is None:
        nama = click.prompt("Nama lengkap")
        email = click.prompt("Email").strip().lower()
        if Pengguna.query.filter_by(email=email).first():
            raise click.ClickException("Email itu sudah dipakai akun lain.")

    sandi = click.prompt("Kata sandi", hide_input=True, confirmation_prompt=True)
    if len(sandi) < 8:
        raise click.ClickException("Kata sandi minimal 8 karakter.")

    peran = "developer" if dev else "admin"

    if p:
        p.password_hash, p.peran = hash_password(sandi), peran
    else:
        db.session.add(Pengguna(
            nama_lengkap=nama, username=username, email=email,
            password_hash=hash_password(sandi), peran=peran))
        click.echo(f"Akun {peran.upper()} '{username}' dibuat.")
    db.session.commit()


@app.cli.command("daftar-pendaftar")
def daftar_pendaftar():
    for d in PendaftarPengurus.query.order_by(PendaftarPengurus.dibuat.desc()):
        click.echo(f"{d.id:>3}  {d.dibuat:%d-%m-%Y %H:%M}  "
                   f"{d.nama_lengkap:<25}  WA {d.nomor_wa:<15}  "
                   f"{d.dusun:<20}  {d.umur} th")

@app.cli.command("init-db")
def init_db():
    """Buat semua tabel + jalankan seluruh migrasi kolom yang diperlukan."""
    db.create_all()
    migrasi_admin_lama()
    migrasi_kolom_pendaftar()
    migrasi_kolom_buku()
    migrasi_kolom_profil()
    click.echo("Database siap: tabel & migrasi selesai.")
    
# ============================================================================
# 20. RSS FEED & SITEMAP
# ============================================================================
@app.route("/rss.xml")
def rss():
    berita = Berita.query.order_by(Berita.dibuat.desc()).limit(30).all()
    xml = render_template("rss.xml", berita=berita, sekarang=sekarang_wib())
    resp = make_response(xml)
    resp.headers["Content-Type"] = "application/rss+xml; charset=utf-8"
    return resp


@app.route("/sitemap.xml")
def sitemap():
    halaman = [
        "beranda", "profil", "susunan", "visi_misi",
        "foto", "buku", "tutorial", "faq",
        "administrasi", "alumni", "kategori", "artikel",
    ]
    berita = Berita.query.order_by(Berita.dibuat.desc()).all()
    buku = Buku.query.filter_by(status="published").order_by(Buku.dibuat.desc()).all()
    tutorial = Tutorial.query.order_by(Tutorial.tanggal.desc()).all()

    xml = render_template(
        "sitemap.xml",
        halaman=halaman,
        berita=berita,
        buku=buku,
        tutorial=tutorial,
        sekarang=datetime.now(),
    )
    resp = make_response(xml)
    resp.headers["Content-Type"] = "application/xml; charset=utf-8"
    return resp

# ============================================================================
# 21. ROUTE KHUSUS DEVELOPER
# ============================================================================
@app.route("/developer")
@wajib_developer
def developer_panel():
    daftar_pengguna = Pengguna.query.order_by(Pengguna.dibuat.desc()).all()
    return render_template("developer_panel.html", daftar_pengguna=daftar_pengguna)


@app.route("/developer/ubah-peran/<int:id>", methods=["POST"])
@wajib_developer
def developer_ubah_peran(id):
    pengguna = db.get_or_404(Pengguna, id)
    peran_baru = request.form.get("peran")

    if peran_baru in ["developer", "admin", "anggota"]:
        if pengguna.id == g.pengguna.id and peran_baru != "developer":
            flash("Anda tidak bisa menurunkan peran Anda sendiri.", "galat")
        else:
            pengguna.peran = peran_baru
            db.session.commit()
            flash(f"Peran {pengguna.nama_lengkap} berhasil diubah menjadi {peran_baru.upper()}.", "sukses")
    else:
        flash("Peran tidak valid.", "galat")

    return redirect(url_for("developer_panel"))

# ============================================================================
# AUTO-INIT DB UNTUK PRODUCTION (Railway / Render)
# ============================================================================
def _auto_init_db():
    """Init database saat startup — idempotent, aman diulang."""
    try:
        with app.app_context():
            db.create_all()
            migrasi_admin_lama()
            migrasi_kolom_pendaftar()
            migrasi_kolom_buku()
            migrasi_kolom_profil()
        app.logger.info("[SIPNU] Database initialized.")
    except Exception as e:
        app.logger.warning(f"[SIPNU] Auto-init DB gagal: {e}")


if os.environ.get("RAILWAY_ENVIRONMENT") or os.environ.get("RENDER") or \
   os.environ.get("FLASK_ENV") == "production":
    _auto_init_db()

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=not os.environ.get("RENDER"))