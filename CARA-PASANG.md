# Cara memasang pembaruan tampilan SIPNU

Paket ini berisi **tampilan baru** (front-end) dan, secara terpisah dan opsional, **perbaikan backend**
hasil review kode. Tidak ada berkas database (`instance/`) atau foto (`static/uploads/`) di dalamnya,
jadi data Anda aman dari tertimpa.

## A. Pasang tampilan baru (wajib untuk melihat desain baru)

1. **Cadangkan** folder proyek Anda (terutama `instance/` dan `static/uploads/`).
2. Ekstrak zip ini, lalu salin isinya ke folder proyek dan pilih **Timpa**:

   | Dari paket | Ke proyek |
   |---|---|
   | `templates/base.html`, `beranda.html`, `foto.html`, `galat.html` | `templates/` |
   | `static/css/style.css` | `static/css/` |
   | `static/js/app.js` | `static/js/` |
   | `static/fonts/` (4 berkas, termasuk lisensi) | `static/fonts/` (folder baru) |

   Templat lain (`profil.html`, `susunan.html`, `masuk.html`, dst.) **tidak berubah** dan otomatis ikut tampil baru lewat CSS.
3. Jalankan `python app.py`, buka `http://127.0.0.1:5000`, lalu tekan **Ctrl + F5** agar peramban tidak memakai CSS/JS lama.

`app.py` Anda tidak perlu diubah untuk langkah A. Tampilan baru berjalan di atas backend yang sekarang.

## B. Pasang perbaikan backend (sangat disarankan sebelum situs diumumkan)

Isi `opsional-backend/` sudah diuji (lihat `REVIEW-DAN-DEBUG.md`). Ada dua cara:

- **Jika `app.py` dan `models.py` Anda belum berubah sejak zip yang Anda kirim:** salin
  `opsional-backend/app.py`, `models.py`, dan `requirements.txt` ke proyek (timpa), lalu
  `pip install -r requirements.txt` (ada tambahan `tzdata`, dibutuhkan di Windows untuk zona waktu WIB).
- **Jika sudah Anda ubah sendiri:** jangan menimpa. Terapkan perubahan lewat
  `PERUBAHAN-app.diff` dan `PERUBAHAN-models.diff` (format `diff -u`; di VS Code buka dan salin per bagian,
  atau jalankan `patch -p0 < PERUBAHAN-app.diff`).

**Wajib setelah memasang backend ini di Render:** pastikan variabel `SECRET_KEY` sudah diisi di
*Environment* Render. Tanpa itu aplikasi sengaja menolak start (ini yang menutup celah pemalsuan sesi admin).
Di komputer Anda sendiri tidak ada yang berubah: `python app.py` tetap jalan tanpa `SECRET_KEY`.

Buat kunci acak dengan:
```
python -c "import secrets; print(secrets.token_hex(32))"
```

## C. Yang berubah dan perlu Anda ketahui

- Tema bawaan sekarang **gelap**; pilihan terang/gelap pengunjung tetap diingat.
- **Latar kolase foto dihapus** karena berat di GPU/baterai ponsel dan membuat teks sulit dibaca.
  Foto kegiatan sekarang tampil di lingkaran hero dan kartu.
- Font **dihosting sendiri** (Bricolage Grotesque dan Plus Jakarta Sans, lisensi OFL ada di `static/fonts/`),
  tidak lagi memanggil Google Fonts. Total sekitar 69 KB.
- Kolom **cari** di header sekarang berfungsi: mencari judul di Foto Kegiatan (30 berita terbaru).
  Tekan `/` di papan ketik untuk langsung mengetik.
- Di ponsel, menu ikon pindah ke **bilah bawah** agar mudah dijangkau ibu jari.
- Hero memasangkan foto dan keterangan dari **berita terbaru yang punya foto**; kartu di bawahnya
  menampilkan kegiatan sebelumnya (tidak mengulang berita yang sama).

## D. Berkas yang aman dihapus

- `server.py` (contoh Flask kosong, tidak dipakai `Procfile`).
- `templates/pendaftaran.html` (tidak dirujuk rute mana pun sejak menu Pendaftaran dipindah).
