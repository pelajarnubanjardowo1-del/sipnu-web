"""Model database SIPNU: Pengguna (admin & anggota), Berita, Profil, Pendaftar, Buku."""

import re
from datetime import datetime
from zoneinfo import ZoneInfo

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def sekarang_wib():
    """Waktu WIB tanpa zona (naive)."""
    return datetime.now(ZoneInfo("Asia/Jakarta")).replace(tzinfo=None)


DAFTAR_KATEGORI = ["Berita", "Daerah", "Kaderisasi", "Informasi"]


class Pengguna(db.Model):
    __tablename__ = "pengguna"
    id = db.Column(db.Integer, primary_key=True)
    nama_lengkap = db.Column(db.String(80), nullable=False)
    username = db.Column(db.String(30), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    peran = db.Column(db.String(20), nullable=False, default="anggota") # developer, admin, anggota
    dibuat = db.Column(db.DateTime, nullable=False, default=sekarang_wib)

    @property
    def adalah_developer(self):
        return self.peran == "developer"

    @property
    def adalah_admin(self):
        # Developer secara otomatis memiliki hak akses Admin
        return self.peran in ("admin", "developer")

    @property
    def label_peran(self):
        return {
            "developer": "Developer",
            "admin": "Admin",
            "anggota": "Anggota"
        }.get(self.peran, "Anggota")

    @property
    def inisial(self):
        kata = self.nama_lengkap.split()
        return "".join(k[0] for k in kata[:2]).upper() or "?"


class ProfilKonten(db.Model):
    __tablename__ = "profil_konten"
    id = db.Column(db.Integer, primary_key=True)
    judul = db.Column(db.String(200), nullable=False)
    isi = db.Column(db.Text, nullable=False)
    foto = db.Column(db.String(500))
    posisi_foto = db.Column(db.String(20), nullable=False, default="tengah")
    foto_detail = db.Column(db.Text, nullable=True)  # BARU: JSON list {file, posisi}
    diperbarui = db.Column(db.DateTime, nullable=False, default=sekarang_wib, onupdate=sekarang_wib)
    diperbarui_oleh = db.Column(db.String(50), nullable=False, default="admin")


class Berita(db.Model):
    __tablename__ = "berita"
    id = db.Column(db.Integer, primary_key=True)
    judul = db.Column(db.String(200), nullable=False)
    deskripsi = db.Column(db.Text, nullable=False)
    kategori = db.Column(db.String(100), nullable=False, default="Berita")
    foto = db.Column(db.String(500))
    penulis = db.Column(db.String(50), nullable=False, default="admin")
    dibuat = db.Column(db.DateTime, nullable=False, default=sekarang_wib)

    @property
    def kategori_list(self):
        return [k for k in self.kategori.split(",") if k]

    @property
    def waktu(self):
        return self.dibuat

    @property
    def ringkas(self):
        # Buang tag HTML terlebih dahulu, lalu rapikan spasi
        teks = re.sub(r"<[^>]+>", " ", self.deskripsi or "")
        teks = re.sub(r"\s+", " ", teks).strip()
        return teks if len(teks) <= 140 else teks[:137].rstrip() + "..."


class PendaftarPengurus(db.Model):
    __tablename__ = "pendaftar_pengurus"
    id = db.Column(db.Integer, primary_key=True)
    nama_lengkap = db.Column(db.String(80), nullable=False)
    nomor_wa = db.Column(db.String(25), nullable=False)
    dusun = db.Column(db.String(100), nullable=False)
    umur = db.Column(db.Integer, nullable=False)
    link_grub = db.Column(db.String(500), nullable=True)
    dibuat = db.Column(db.DateTime, nullable=False, default=sekarang_wib)
    sinkron_gsheet = db.Column(db.Boolean, default=False)


class Pengaturan(db.Model):
    __tablename__ = "pengaturan"
    kunci = db.Column(db.String(50), primary_key=True)
    nilai = db.Column(db.Text, nullable=True)
    

class ResetToken(db.Model):
    __tablename__ = 'reset_token'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('pengguna.id'), nullable=False)
    token = db.Column(db.String(128), unique=True, nullable=False, index=True)
    kedaluwarsa = db.Column(db.DateTime, nullable=False)
    dipakai = db.Column(db.Boolean, default=False)
    dibuat = db.Column(db.DateTime, default=sekarang_wib)


# ============================================================================
# MODEL UNTUK BUKU
# ============================================================================
class Buku(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    judul = db.Column(db.String(200), nullable=False)
    penulis = db.Column(db.String(100), nullable=False)
    penerbit = db.Column(db.String(150), nullable=True)
    kategori = db.Column(db.String(100), nullable=True)
    tahun = db.Column(db.String(10), nullable=True)
    halaman = db.Column(db.Integer, nullable=True)
    deskripsi = db.Column(db.Text, nullable=True)
    cover = db.Column(db.String(255), nullable=True)
    file_pdf = db.Column(db.String(255), nullable=True)
    
    # TAMBAHKAN DUA BARIS INI (app.py memanggil .dibuat, html memanggil .waktu)
    dibuat = db.Column(db.DateTime, default=sekarang_wib, nullable=False)
    waktu  = db.Column(db.DateTime, default=sekarang_wib, nullable=False)
    # BARU — 'draft' atau 'published' (default: published agar data lama tetap tampil)
    status = db.Column(db.String(20), nullable=False, default="published")
    
class Album(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    judul = db.Column(db.String(200), nullable=False)
    deskripsi = db.Column(db.Text, nullable=True)
    tanggal = db.Column(db.DateTime, default=sekarang_wib)
    fotos = db.relationship('Foto', backref='album', lazy=True, cascade='all, delete-orphan')

class Foto(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    album_id = db.Column(db.Integer, db.ForeignKey('album.id'), nullable=False)
    judul = db.Column(db.String(200), nullable=False)
    file_foto = db.Column(db.String(255), nullable=False)
    tanggal = db.Column(db.DateTime, default=sekarang_wib)
    
class Pengurus(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nama = db.Column(db.String(100), nullable=False)
    jabatan = db.Column(db.String(100), nullable=False)
    tipe = db.Column(db.String(50), nullable=False, default='BPH') # Isi: 'BPH', 'Departemen', 'Lembaga'
    foto = db.Column(db.String(255), nullable=True)
    urutan = db.Column(db.Integer, default=0) # Untuk mengatur urutan tampil
    organisasi = db.Column(db.String(20), nullable=False, default='IPNU') # 'IPNU' atau 'IPPNU'

class Proker(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    divisi = db.Column(db.String(100), nullable=False) # Contoh: "KETUA", "DEPARTEMEN KADERISASI"
    isi = db.Column(db.Text, nullable=False) # Poin-poin program kerja (dipisah enter/baris baru)
    urutan = db.Column(db.Integer, default=0)
    organisasi = db.Column(db.String(20), nullable=False, default='IPNU') # 'IPNU' atau 'IPPNU'
    
class VisiMisi(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    visi = db.Column(db.Text, nullable=False, default="")
    misi = db.Column(db.Text, nullable=False, default="")
    diperbarui = db.Column(db.DateTime, default=sekarang_wib, onupdate=sekarang_wib)

class Alumni(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nama = db.Column(db.String(100), nullable=False)
    asal = db.Column(db.String(150), nullable=True) # Contoh: SMK Negeri 1 / Desa Banjardowo
    no_hp = db.Column(db.String(20), nullable=True)
    periode = db.Column(db.String(50), nullable=False) # Contoh: 2020-2022
    tahun = db.Column(db.String(10), nullable=True) # Contoh: 2022
    dibuat = db.Column(db.DateTime, default=sekarang_wib)
    
class Administrasi(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    judul = db.Column(db.String(200), nullable=False)
    deskripsi = db.Column(db.Text, nullable=True)
    file_pdf = db.Column(db.String(255), nullable=False)
    tanggal = db.Column(db.DateTime, default=sekarang_wib)
    
class Tutorial(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    judul = db.Column(db.String(200), nullable=False)
    isi = db.Column(db.Text, nullable=False)
    gambar = db.Column(db.String(255), nullable=True)
    penulis = db.Column(db.String(100), default="Admin")
    tanggal = db.Column(db.DateTime, default=sekarang_wib)

class FAQ(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    pertanyaan = db.Column(db.String(255), nullable=False)
    jawaban = db.Column(db.Text, nullable=False)