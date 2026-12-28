import os
from werkzeug.security import generate_password_hash
from sqlalchemy import inspect, text

from app import app, db
from models import (
    Pengguna, ProfilKonten, Berita, Buku, Album, Foto,
    Pengurus, Proker, Alumni, Administrasi, Tutorial, FAQ,
    VisiMisi, PendaftarPengurus, ResetToken, sekarang_wib,
)


def _hash(pw: str) -> str:
    return generate_password_hash(pw, method="scrypt")


def _pastikan_migrasi_kolom():
    """Tambah kolom tambahan bila belum ada (aman dijalankan berulang)."""
    insp = inspect(db.engine)

    if insp.has_table("buku"):
        kolom = {k["name"] for k in insp.get_columns("buku")}
        if "status" not in kolom:
            db.session.execute(text(
                "ALTER TABLE buku ADD COLUMN status VARCHAR(20) "
                "NOT NULL DEFAULT 'published'"))
            db.session.commit()

    if insp.has_table("pendaftar_pengurus"):
        kolom = {k["name"] for k in insp.get_columns("pendaftar_pengurus")}
        if "link_grub" not in kolom:
            db.session.execute(text(
                "ALTER TABLE pendaftar_pengurus ADD COLUMN link_grub VARCHAR(500)"))
        if "sinkron_gsheet" not in kolom:
            db.session.execute(text(
                "ALTER TABLE pendaftar_pengurus ADD COLUMN sinkron_gsheet "
                "BOOLEAN DEFAULT FALSE"))
        db.session.commit()


def seed_akun():
    if not Pengguna.query.filter_by(username="dev").first():
        db.session.add(Pengguna(
            nama_lengkap="Developer SIPNU",
            username="dev",
            email="dev@banjardowo.id",
            password_hash=_hash("dev12345"),
            peran="developer",
        ))
    if not Pengguna.query.filter_by(username="admin").first():
        db.session.add(Pengguna(
            nama_lengkap="Admin PR IPNU IPPNU",
            username="admin",
            email="admin@banjardowo.id",
            password_hash=_hash("admin12345"),
            peran="admin",
        ))
    db.session.commit()
    print("✓ Akun developer & admin siap.")


def seed_profil():
    if not db.session.get(ProfilKonten, 1):
        db.session.add(ProfilKonten(
            id=1,
            judul="Sejarah Singkat IPNU & IPPNU",
            isi=(
                "Nahdlatul Ulama (NU) berdiri pada 31 Januari 1926 di Surabaya.\n"
                "Ikatan Pelajar Nahdlatul Ulama (IPNU) berdiri 24 Februari 1954 di Semarang.\n"
                "Ikatan Pelajar Putri Nahdlatul Ulama (IPPNU) berdiri 2 Maret 1955 di Malang."
            ),
            diperbarui_oleh="seed",
        ))
        db.session.commit()
        print("✓ ProfilKonten dibuat.")


def seed_visi_misi():
    if not db.session.get(VisiMisi, 1):
        db.session.add(VisiMisi(
            id=1,
            visi=(
                "Menjadi organisasi pelajar Nahdlatul Ulama yang berkarakter, "
                "berprestasi, serta berlandaskan nilai-nilai Ahlussunnah Wal Jama'ah "
                "untuk mewujudkan generasi muda yang berilmu, berakhlak, dan berdaya guna."
            ),
            misi=(
                "Menanamkan nilai keislaman, keindonesiaan, dan ke-NU-an pada setiap kader.\n"
                "Meningkatkan kualitas intelektual dan spiritual pelajar melalui pendidikan, pelatihan, dan dakwah.\n"
                "Mengembangkan potensi, bakat, dan kreativitas pelajar.\n"
                "Menjadi wadah perjuangan pelajar untuk membentuk solidaritas dan kepedulian sosial."
            ),
        ))
        db.session.commit()
        print("✓ VisiMisi dibuat.")


def seed_faq():
    if FAQ.query.count() > 0:
        return
    faq_awal = [
        ("Bagaimana cara mendaftar menjadi anggota PR IPNU IPPNU Desa Banjardowo?",
         "Pendaftaran dapat dilakukan melalui menu <strong>Layanan &rarr; Gabung Anggota</strong> "
         "atau datang langsung ke sekretariat."),
        ("Apa saja syarat menjadi anggota IPNU / IPPNU?",
         "Pelajar putra/putri beragama Islam, berdomisili di Desa Banjardowo, "
         "serta bersedia mengikuti AD/ART dan program kaderisasi."),
        ("Kapan dan di mana alamat sekretariat?",
         "Jl. Semeru, Banjardowo, Kec. Jombang, Kab. Jombang, Jawa Timur 61419. "
         "Jam layanan Senin–Sabtu 15.00–20.00 WIB."),
        ("Kegiatan apa saja yang dilaksanakan?",
         "Kaderisasi (Makesta/Lakmud), kajian Aswaja, bakti sosial, lomba pelajar, "
         "serta kolaborasi dengan sekolah dan lembaga NU."),
        ("Bagaimana cara mengunduh dokumen administrasi atau SK kepengurusan?",
         "Buka menu <strong>Telusuri &rarr; Dokumen</strong> (Data Administrasi)."),
        ("Apakah tersedia buku digital atau modul kaderisasi?",
         "Tersedia di menu <strong>Postingan &rarr; Buku</strong>."),
        ("Bagaimana menghubungi pengurus bila ada kendala?",
         "Hubungi WhatsApp resmi di footer atau email "
         "ipnu.ippnu.banjardowo@gmail.com."),
    ]
    for q, a in faq_awal:
        db.session.add(FAQ(pertanyaan=q, jawaban=a))
    db.session.commit()
    print(f"✓ {len(faq_awal)} FAQ dibuat.")


def seed_buku():
    if Buku.query.count() > 0:
        return
    buku_awal = [
        Buku(
            judul="Modul Kaderisasi IPNU",
            penulis="PW IPNU Jawa Timur",
            penerbit="PW IPNU Jatim",
            kategori="Modul Kaderisasi",
            tahun="2024",
            halaman=96,
            deskripsi="Panduan lengkap pelaksanaan Makesta dan Lakmud bagi kader IPNU.",
            status="published",
        ),
        Buku(
            judul="Perisai Pelajar",
            penulis="PC IPNU IPPNU Jombang",
            penerbit="PC IPNU IPPNU Jombang",
            kategori="Ke-NU-an & Aswaja",
            tahun="2023",
            halaman=64,
            deskripsi="Buku pegangan pelajar NU tentang nilai Aswaja dan ke-NU-an.",
            status="published",
        ),
        Buku(
            judul="Pedoman Administrasi Organisasi",
            penulis="Tim Administrasi",
            penerbit="PR IPNU IPPNU Banjardowo",
            kategori="Pedoman Administrasi",
            tahun="2025",
            halaman=48,
            deskripsi="Template surat menyurat, SK, dan administrasi kesekretariatan.",
            status="draft",
        ),
    ]
    db.session.add_all(buku_awal)
    db.session.commit()
    print(f"✓ {len(buku_awal)} buku dibuat.")


def seed_pengurus():
    if Pengurus.query.count() > 0:
        return
    pengurus_awal = [
        ("Cahyo Saputro", "Ketua", "BPH", "IPNU", 1),
        ("M. Fahri Ramadhan", "Wakil Ketua", "BPH", "IPNU", 2),
        ("Rafi Ahmad", "Sekretaris", "BPH", "IPNU", 3),
        ("Dimas Prasetyo", "Bendahara", "BPH", "IPNU", 4),
        ("Siti Aisyah", "Ketua", "BPH", "IPPNU", 1),
        ("Nurul Hidayah", "Wakil Ketua", "BPH", "IPPNU", 2),
        ("Dewi Lestari", "Sekretaris", "BPH", "IPPNU", 3),
        ("Ayu Safitri", "Bendahara", "BPH", "IPPNU", 4),
        ("Aditya Nugroho", "Koor. Departemen Kaderisasi", "Departemen Kaderisasi", "IPNU", 5),
        ("Fajar Maulana", "Anggota Departemen Kaderisasi", "Departemen Kaderisasi", "IPNU", 6),
        ("Putri Ramadhani", "Koor. Departemen Kaderisasi", "Departemen Kaderisasi", "IPPNU", 5),
    ]
    for nama, jab, tipe, org, urut in pengurus_awal:
        db.session.add(Pengurus(
            nama=nama, jabatan=jab, tipe=tipe, organisasi=org, urutan=urut,
        ))
    db.session.commit()
    print(f"✓ {len(pengurus_awal)} pengurus dibuat.")


def seed_proker():
    if Proker.query.count() > 0:
        return
    proker_awal = [
        ("KETUA", "Mengatur rapat pleno\nMengawasi kegiatan departemen\nMewakili organisasi di forum eksternal"),
        ("DEPARTEMEN KADERISASI", "Melaksanakan Makesta dan Lakmud\nPembinaan kader rutin\nPengkaderan santri dan pelajar"),
        ("DEPARTEMEN DAKWAH", "Kajian Aswaja bulanan\nPeringatan hari besar Islam\nBimbingan keagamaan pelajar"),
        ("DEPARTEMEN OSB", "Futsal dan badminton bersama\nLomba seni dan kreativitas\nOutbound pelajar"),
    ]
    for i, (div, isi) in enumerate(proker_awal, start=1):
        db.session.add(Proker(
            divisi=div, isi=isi, organisasi="Bersama", urutan=i,
        ))
    print(f"✓ {len(proker_awal)} proker dibuat.")


def seed_alumni():
    if Alumni.query.count() > 0:
        return
    alumni_awal = [
        ("Ahmad Zaky", "SMK Negeri 1 Jombang", "081210001111", "2020-2022", "2022"),
        ("Fathimah Az-Zahra", "MA Al-Hidayah", "081210002222", "2020-2022", "2022"),
        ("Rizqi Ramadhan", "Desa Banjardowo", "081210003333", "2018-2020", "2020"),
    ]
    for nama, asal, hp, periode, tahun in alumni_awal:
        db.session.add(Alumni(nama=nama, asal=asal, no_hp=hp, periode=periode, tahun=tahun))
    db.session.commit()
    print(f"✓ {len(alumni_awal)} alumni dibuat.")


def seed_tutorial():
    if Tutorial.query.count() > 0:
        return
    tutorial_awal = [
        Tutorial(
            judul="Cara Menggunakan Fitur Pencarian di SIPNU",
            isi=(
                "<p>Untuk mencari berita, artikel, buku, atau tutorial, gunakan kotak pencarian "
                "di pojok kanan atas header.</p>"
                "<p>Ketik kata kunci minimal 2 karakter, lalu tekan Enter.</p>"
            ),
            penulis="Admin SIPNU",
        ),
        Tutorial(
            judul="Panduan Mendaftar Anggota PR IPNU IPPNU Banjardowo",
            isi=(
                "<p>Pendaftaran bisa dilakukan melalui menu <strong>Layanan → Gabung Anggota</strong>. "
                "Isi formulir Google Form yang tersedia.</p>"
            ),
            penulis="Admin SIPNU",
        ),
    ]
    db.session.add_all(tutorial_awal)
    db.session.commit()
    print(f"✓ {len(tutorial_awal)} tutorial dibuat.")


def seed_galeri():
    if Album.query.count() > 0:
        return
    album = Album(
        judul="Kegiatan Makesta 2025",
        deskripsi="Dokumentasi kegiatan Masa Kesetiaan Anggota (Makesta) PR IPNU IPPNU Banjardowo.",
    )
    db.session.add(album)
    db.session.flush()

    # Catatan: file_foto diisi placeholder teks; ganti dengan nama file yang
    # sudah diunggah di static/uploads/ bila ingin tampil sebagai gambar.
    for i, judul in enumerate([
        "Pembukaan Makesta",
        "Materi Ke-NU-an",
        "Sesi Outbound",
    ], start=1):
        db.session.add(Foto(
            album_id=album.id,
            judul=judul,
            file_foto=f"placeholder-makesta-{i}.jpg",
        ))
    db.session.commit()
    print("✓ Album + 3 foto galeri dibuat (placeholder).")

def seed_administrasi():
    if Administrasi.query.count() > 0:
        return

    folder = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "static", "uploads", "dokumen"
    )
    os.makedirs(folder, exist_ok=True)

    # PDF 1-halaman kosong yang valid (tanpa dependensi eksternal)
    pdf_minimal = (
        b"%PDF-1.4\n"
        b"1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj\n"
        b"2 0 obj<< /Type /Pages /Kids [3 0 R] /Count 1 >>endobj\n"
        b"3 0 obj<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >>endobj\n"
        b"xref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n"
        b"0000000052 00000 n \n0000000101 00000 n \n"
        b"trailer<< /Size 4 /Root 1 0 R >>\nstartxref\n163\n%%EOF"
    )

    dokumen_awal = [
        ("SK Kepengurusan 2024-2026",
         "SK resmi pengesahan pengurus PR IPNU IPPNU Desa Banjardowo periode 2024-2026."),
        ("Pedoman Administrasi Kesekretariatan",
         "Panduan surat-menyurat dan administrasi kesekretariatan organisasi."),
    ]
    for i, (judul, desk) in enumerate(dokumen_awal, start=1):
        nama = f"seed-dokumen-{i}.pdf"
        path = os.path.join(folder, nama)
        if not os.path.exists(path):
            with open(path, "wb") as f:
                f.write(pdf_minimal)
        db.session.add(Administrasi(judul=judul, deskripsi=desk, file_pdf=nama))
    db.session.commit()
    print(f"✓ {len(dokumen_awal)} dokumen administrasi contoh dibuat.")

def seed_berita():
    if Berita.query.count() > 0:
        return
    berita_awal = [
        {
            "judul": "PR IPNU IPPNU Banjardowo Sukses Gelar Makesta 2025",
            "kategori": "Kaderisasi",
            "deskripsi": (
                "<p>PR IPNU IPPNU Desa Banjardowo berhasil menyelenggarakan kegiatan "
                "Masa Kesetiaan Anggota (Makesta) yang diikuti puluhan pelajar.</p>"
                "<p>Kegiatan berlangsung selama dua hari penuh dengan materi ke-NU-an, "
                "Aswaja, dan pengembangan karakter.</p>"
            ),
        },
        {
            "judul": "Kajian Aswaja Rutin Kembali Digelar Bulan Ini",
            "kategori": "Informasi",
            "deskripsi": (
                "<p>Kajian Ahlussunnah wal Jama'ah rutin kembali digelar di sekretariat "
                "PR IPNU IPPNU Banjardowo pada akhir pekan.</p>"
            ),
        },
        {
            "judul": "Kolaborasi Pelajar NU Banjardowo dengan Sekolah Sekitar",
            "kategori": "Daerah",
            "deskripsi": (
                "<p>Dalam rangka memperluas kaderisasi, pengurus menjalin kerja sama "
                "dengan beberapa sekolah di wilayah Kecamatan Jombang.</p>"
            ),
        },
    ]
    for b in berita_awal:
        db.session.add(Berita(
            judul=b["judul"],
            kategori=b["kategori"],
            deskripsi=b["deskripsi"],
            penulis="admin",
        ))
    db.session.commit()
    print(f"✓ {len(berita_awal)} berita contoh dibuat.")


def main():
    with app.app_context():
        print("Membuat semua tabel…")
        db.create_all()
        _pastikan_migrasi_kolom()

        seed_akun()
        seed_profil()
        seed_visi_misi()
        seed_faq()
        seed_buku()
        seed_pengurus()
        seed_proker()
        seed_alumni()
        seed_tutorial()
        seed_galeri()
        seed_administrasi()
        seed_berita()

        print("\n=== RINGKASAN DATABASE ===")
        print(f"Pengguna         : {Pengguna.query.count()}")
        print(f"Berita           : {Berita.query.count()}")
        print(f"Buku             : {Buku.query.count()}")
        print(f"Pengurus         : {Pengurus.query.count()}")
        print(f"Proker           : {Proker.query.count()}")
        print(f"Alumni           : {Alumni.query.count()}")
        print(f"Tutorial         : {Tutorial.query.count()}")
        print(f"FAQ              : {FAQ.query.count()}")
        print(f"Album / Foto     : {Album.query.count()} / {Foto.query.count()}")
        print("\nAkun login default:")
        print("  Developer → username: dev   | password: dev12345")
        print("  Admin     → username: admin | password: admin12345")
        print("\n⚠ Segera ganti kata sandi setelah login pertama!")


if __name__ == "__main__":
    main()