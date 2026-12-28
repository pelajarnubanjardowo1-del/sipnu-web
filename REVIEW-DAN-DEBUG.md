# Review kode dan laporan debug: SIPNU

**Yang ditinjau:** zip yang Anda kirim (`app.py` 746 baris, `models.py`, semua templat, CSS/JS, `Procfile`, `requirements.txt`).

**Cara membaca label:**
- **TERBUKTI** = saya mereproduksi masalahnya di salinan terpisah (database dan foto Anda tidak disentuh) dan melihat dampaknya langsung.
- **TERUJI** = perbaikannya saya jalankan ulang terhadap reproduksi yang sama dan hasilnya berubah sesuai harapan.
- **USULAN** = belum saya uji secara khusus.

---

## Ringkasan

- Fondasi backend sudah baik (daftar di bagian "Yang sudah baik"). Ini kode yang rapi untuk proyek organisasi.
- Ada **1 celah kritis**, **2 masalah tinggi**, **4 sedang**, dan beberapa catatan efisiensi. Semua yang kritis dan tinggi sudah saya reproduksi dan perbaiki.
- Satu-satunya perbaikan yang butuh tindakan Anda di luar kode: isi `SECRET_KEY` di Environment Render.

**Putusan: perbaiki dulu bagian Kritis dan Tinggi sebelum alamat situs diumumkan ke publik.** Sisanya boleh bertahap.

---

## Kritis

### K1. `SECRET_KEY` bawaan membuat siapa pun bisa menjadi admin (`app.py` baris ±56) · TERBUKTI · TERUJI
- **Masalah:** bila variabel `SECRET_KEY` lupa diisi di Render, aplikasi memakai kunci bawaan yang tertulis di kode.
- **Bukti:** tanpa mengetahui kata sandi siapa pun, saya membuat cookie sesi `{"pid": <id admin>}` yang ditandatangani kunci bawaan, lalu `GET /admin` dengan cookie itu menghasilkan **HTTP 200 (masuk sebagai admin)**.
- **Dampak:** pengambilalihan penuh: bisa menambah dan menghapus berita, mengubah profil, mengunggah file.
- **Perbaikan (diterapkan di `opsional-backend/app.py`):**
  ```python
  def _ambil_secret_key():
      kunci = os.environ.get("SECRET_KEY")
      if kunci:
          return kunci
      if os.environ.get("RENDER"):   # Render mengisi variabel ini otomatis
          raise RuntimeError("SECRET_KEY belum diatur di Environment Render.")
      return "kunci-pengembangan-hanya-lokal"
  ```
- **Hasil uji:** di Render tanpa kunci aplikasi menolak start; di komputer lokal tetap jalan; cookie yang dipalsukan dengan kunci lama kini **ditolak (302 ke login)**.
- **Tindakan Anda:** pastikan `SECRET_KEY` berisi teks acak panjang di Render, dan **jangan pernah memakai kunci bawaan itu**.

---

## Tinggi

### T1. Pembatas percobaan memakai IP proxy, bukan IP pengunjung (`dibatasi`/`catat`, rute `login` dan `daftar`) · TERBUKTI · TERUJI
- **Masalah:** di balik Render, `request.remote_addr` adalah alamat proxy yang sama untuk semua orang. Kunci pembatas (`masuk:{ip}:{identitas}`, `daftar:{ip}`) jadi bersifat global.
- **Dampak 1 (penguncian akun):** penyerang dari IP mana pun cukup salah sandi 5 kali pada akun korban, lalu **pemilik asli yang mengetik sandi benar mendapat HTTP 429** selama 10 menit. Ini bisa dipakai untuk mengunci akun admin terus-menerus.
- **Dampak 2 (pendaftaran sah ditolak):** dari 14 siswa dengan IP asli berbeda, **4 ditolak** karena batas 10 per jam dihitung satu untuk semua.
- **Perbaikan:**
  ```python
  from werkzeug.middleware.proxy_fix import ProxyFix
  app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1)   # 1 lapis proxy (Render)
  ```
  Jika kelak ditambah Cloudflare di depan Render, ubah `x_for=2`.
- **Hasil uji:** penyerang tetap terkunci untuk IP-nya sendiri (percobaan ke-6 mendapat 429); pemilik akun dari IP lain **berhasil masuk (302)**; 14 dari 14 pendaftar berbeda diterima; satu IP yang mendaftar berulang tetap dibatasi setelah 10.

### T2. Foto lama dihapus **sebelum** commit database: bila commit gagal, foto hilang tapi berita tetap ada (`admin_hapus`, `admin_ubah`, `admin_profil`) · TERBUKTI · TERUJI
- **Masalah:** urutannya `hapus_foto(...)` lalu `db.session.commit()`. Neon gratis bisa memutus koneksi kapan saja.
- **Bukti:** dengan commit yang saya paksa gagal, hasilnya HTTP 500, **baris berita masih ada, file fotonya sudah hilang permanen** (halaman akan menampilkan gambar rusak, dan foto tidak bisa dipulihkan).
- **Perbaikan:** commit dulu, hapus file sesudahnya (pola yang sama di ketiga rute):
  ```python
  foto_lama = b.foto
  db.session.delete(b)           # atau: ganti b.foto = foto_baru
  db.session.commit()            # data dulu
  hapus_foto(foto_lama)          # baru bersihkan file
  ```
- **Hasil uji:** pada jalur normal foto lama terhapus dan foto baru ada; pada commit gagal **foto yang sedang dipakai tetap utuh** (4/4 skenario lulus untuk `admin_ubah` dan `admin_profil`, plus `admin_hapus`).
- **Catatan sisa:** pada commit gagal, foto *baru* yang sudah terunggah menjadi yatim di penyimpanan. Dampaknya kecil (hanya sampah file), bukan kehilangan data.

---

## Sedang

### S1. Waktu disimpan memakai jam server; di Render (UTC) tanggal bisa salah satu hari · TERBUKTI · TERUJI
- **Masalah:** `default=datetime.now` memakai zona waktu mesin. Laptop Anda WIB, Render UTC.
- **Bukti:** berita diunggah pukul 01.00 WIB tanggal 15 Nov dicatat server sebagai 14 Nov 18.00, sehingga `berita.html` menampilkan "14 November" padahal seharusnya 15.
- **Perbaikan (`models.py`):**
  ```python
  from zoneinfo import ZoneInfo
  def sekarang_wib():
      return datetime.now(ZoneInfo("Asia/Jakarta")).replace(tzinfo=None)
  # lalu: default=sekarang_wib, onupdate=sekarang_wib ; waktu_lalu() memakai sekarang_wib()
  ```
  Tambahkan `tzdata` ke `requirements.txt` (Windows tidak punya basis data zona waktu bawaan).
- **Hasil uji:** pada proses yang berjalan di UTC, `sekarang_wib()` selisih tepat +7,00 jam.
- **Catatan data lama:** berita yang dulu dibuat langsung di Render tercatat UTC (7 jam lebih awal). Yang dibuat dari laptop sudah WIB. Tidak ada yang rusak, hanya jam lama di Render yang mundur 7 jam. Bila peduli, koreksi sekali dengan `UPDATE`.

### S2. `PERCOBAAN` tumbuh tanpa batas (memori) · TERBUKTI · TERUJI
- **Masalah:** satu kunci baru tercipta untuk setiap nama pengguna unik yang dicoba, dan kunci hanya dibersihkan bila disentuh lagi. Penyerang dengan nama acak bisa menggemukkan memori proses.
- **Bukti:** 3000 percobaan dengan nama berbeda menghasilkan 3000 entri yang tidak pernah hilang.
- **Perbaikan:** penyapu berkala (maks. 1× per menit) yang membuang kunci kedaluwarsa (`_sapu()` di `opsional-backend/app.py`).
- **Hasil uji:** dengan jam dimajukan 2 jam, satu permintaan baru menyapu **3000 entri menjadi 1**.
- **Catatan jujur:** perbaikan pertama saya (membuang entri kosong saat disentuh) **tidak** menyelesaikan masalah. Pengujian yang membuktikan itu, lalu saya ganti dengan penyapu.
- **USULAN jangka panjang:** bila nanti memakai lebih dari satu worker gunicorn atau Render sering restart, pindahkan ke Flask-Limiter dengan penyimpanan Redis; memori proses tidak dibagi antar worker.

### S3. Header keamanan belum ada, cookie belum `Secure`, `debug=True` bisa terbawa ke server · TERUJI (kode sederhana)
- **Masalah:** tidak ada `X-Content-Type-Options`, `Referrer-Policy`, dsb.; `SESSION_COOKIE_SECURE` masih dikomentari; `app.run(debug=True)` akan membuka debugger Werkzeug (eksekusi kode jarak jauh) jika file dijalankan langsung di server. `Procfile` memakai gunicorn sehingga aman, tapi ini jebakan.
- **Perbaikan (diterapkan):** `after_request` untuk empat header dasar; `SESSION_COOKIE_SECURE=bool(os.environ.get("RENDER"))`; `app.run(debug=not os.environ.get("RENDER"))`.
- **Hasil uji:** keempat header muncul; cookie `Secure` hanya aktif bila `RENDER` ada; kompilasi dan 8 rute normal.
- **USULAN (belum diterapkan):** `Content-Security-Policy`. Skrip inisialisasi tema di `base.html` sengaja inline agar tidak berkedip; CSP perlu `nonce` atau hash untuk itu, serta daftar putih `res.cloudinary.com` (gambar) dan `www.google.com` (peta). Coba dulu dengan `Content-Security-Policy-Report-Only`.

### S4. Halaman galat bawaan Flask (404/500) polos dan tanpa merek · TERUJI
- **Temuan:** audit aksesibilitas saya menandai halaman 404 bawaan (tanpa landmark/struktur). Pengunjung yang salah ketik alamat melihat halaman putih kosong.
- **Perbaikan:** `templates/galat.html` mandiri (tidak memakai `base.html` agar tetap tampil walau database bermasalah) plus penangan `errorhandler(404)` dan `errorhandler(500)` (yang terakhir memanggil `db.session.rollback()`).
- **Hasil uji:** `/berita/999` mengembalikan 404 dengan halaman bermerek; axe 0 pelanggaran.

---

## Rendah dan efisiensi

- **Login: tidak ada batas per IP lintas akun (USULAN).** Kunci hanya `ip+identitas`, jadi satu sandi umum bisa dicoba ke banyak akun (*password spraying*) tanpa terbatasi. Tambahkan batas global, misalnya 30 login gagal per 10 menit per IP.
- **Query `kolase` di setiap render halaman (`data_umum`)**: kini tak dipakai front-end baru, **sudah dibuang** (menghemat 1 query per halaman).
- **Indeks `Berita.dibuat` belum ada** padahal dipakai `ORDER BY ... DESC` di tiga halaman. Tidak terasa untuk puluhan berita; tambahkan `index=True` bila berita sudah ratusan.
- **Gambar Cloudinary** sudah dibatasi 1600 px dan `q_auto` (bagus). Tambahan: `f_auto` dan ukuran khusus kartu (±600 px) akan menghemat data ponsel secara berarti. Contoh: sisipkan `/upload/w_600,f_auto,q_auto/` pada URL untuk gambar kartu.
- **`db.create_all()` dan `migrasi_admin_lama()` jalan saat import**: ikut memperlambat start dingin Render gratis. Wajar sekarang; pakai Flask-Migrate bila skema mulai sering berubah.
- **`requirements.txt` tanpa batas versi** (`>=`): build Render bisa berubah sendiri antar deploy. Kunci versi dari `pip freeze` setelah semuanya stabil.
- **Berkas yatim:** `server.py` (Flask kosong) dan `templates/pendaftaran.html` (tak dirujuk rute mana pun). Hapus agar tidak membingungkan.
- **Jangan membagikan `instance/sipnu.db` dan `.venv`** ke orang lain. Zip yang Anda kirim memuat database berisi email dan hash kata sandi anggota. `.gitignore` Anda sudah benar; yang perlu dijaga adalah kebiasaan membagikan zip.

### Masalah di front-end lama (semua sudah selesai di tampilan baru)
- `backdrop-filter: blur(20–28px)` di tiga lapis kaca yang bertumpuk: berat di GPU dan baterai ponsel (kaca yang menampilkan blur memaksa peramban menggambar ulang latar di belakangnya saat menggulir).
- Latar kolase berupa grid miring seluas layar +20% berisi puluhan ubin (tiap ubin punya `filter` dan `box-shadow`) yang memuat hingga **12 foto ukuran penuh** hanya sebagai latar samar. Itu tambahan data dan kerja gambar yang besar di ponsel, untuk efek yang nyaris tak terlihat di balik kerudung.
- `text-shadow` di tiga aturan dan teks di atas kaca bertumpuk: ketajaman dan kontras turun.
- `scrollbar-width: none` global: pengguna tidak bisa melihat posisi gulir.
- `role="menu"`/`menuitem` pada menu akun tanpa dukungan papan ketik panah: ARIA yang menyesatkan pembaca layar.
- `<h1>SIPNU</h1>` di header setiap halaman, ditambah `<h1>` halaman: dua `h1` per halaman.
- Dua font dimuat dari Google Fonts: kini dihosting sendiri (lebih cepat dan tidak bergantung pihak ketiga).
- Seluruh halaman digulir di dalam kotak `.main`, bukan di jendela: merusak pemulihan posisi gulir, tautan `#anchor`, dan gestur bilah alamat di ponsel.

---

## Yang sudah baik

- **CSRF** aktif untuk semua formulir POST; logout lewat POST.
- **Kata sandi** di-hash (`generate_password_hash`), dan **`HASH_PURA`** menyamakan waktu respons agar nama pengguna tidak bisa ditebak lewat selisih waktu.
- **`session.clear()` saat login** mencegah *session fixation*; yang tersimpan di cookie hanya ID akun, dan peran dibaca ulang dari database tiap permintaan.
- **Unggahan foto:** ekstensi dibatasi, isi diperiksa dengan `Image.verify()`, nama diganti UUID, batas 5 MB, dan `os.path.basename` pada penghapusan file lokal mencegah *path traversal*.
- **Transformasi Cloudinary** (lebar maks. 1600, kualitas otomatis) dan `pool_pre_ping`/`pool_recycle` untuk Neon yang "tidur": pilihan yang tepat untuk layanan gratis.
- Dekorator `wajib_login`/`wajib_admin` rapi dan dipakai konsisten di semua rute admin.

---

## Laporan debug: masalah yang saya temui saat membangun tampilan

| Gejala | Akar masalah | Perbaikan | Pencegahan |
|---|---|---|---|
| Teks hero meluber ke kanan di ponsel | Kolom grid `1fr` bersifat `minmax(auto, 1fr)`, melebar mengikuti isi yang tak bisa dipecah | `minmax(0, 1fr)` dan `min-width: 0` pada anak grid | Selalu pakai `minmax(0, 1fr)` untuk kolom berisi teks |
| Bilah navigasi bawah menyempit di tengah | `justify-self: center` dari tata letak desktop ikut berlaku pada elemen `position: fixed` yang menjadi anak grid | `justify-self: stretch; width: 100%` di aturan ponsel | Uji tiap titik putus dengan pengukuran, bukan hanya tangkapan layar |
| Foto hero tidak cocok dengan keterangan "Kegiatan terbaru" | Foto diambil dari daftar berfoto, keterangan dari berita terbaru; keduanya bisa berbeda | Keduanya dipasangkan dari berita yang sama | Uji jalur data tidak lazim (berita terbaru tanpa foto) |
| Tombol aktif tak terbaca di tema terang | Teks gelap di atas hijau tua (kontras kurang) | Token `--on-brand` per tema | Audit axe di kedua tema, otomatis |
| Angka "404" tidak beraksen emas | Aturan `.halaman-galat p` menimpa `.galat-kode` (spesifisitas) | `.halaman-galat .galat-kode` | Periksa tangkapan layar tiap halaman baru |
| Perbaikan pertama bug S2 tidak bekerja | Saya membersihkan entri kosong, padahal masalahnya entri kedaluwarsa tak pernah disapu | Penyapu berkala | Setiap perbaikan diuji ulang terhadap reproduksinya, bukan dianggap benar |

**Sebagian "kegagalan" saat pengujian ternyata kesalahan alat uji saya sendiri**, bukan bug aplikasi: port yang diblokir Chromium, klien yang sudah login sehingga `/daftar` mengalihkan, token CSRF yang kedaluwarsa setelah jam dimajukan, dan POST dari klien berbeda. Semuanya saya telusuri dulu sebelum menyimpulkan.

**Hasil akhir pengujian pada build gabungan (backend tertambal + tampilan baru):**
- 23/23 pemeriksaan interaksi lulus (tooltip, penanda navigasi, pencarian langsung, penyaring, tema tersimpan, toast, menu akun, akordeon, ponsel tanpa luapan horizontal, bilah bawah selebar layar).
- axe-core (WCAG 2 A/AA + praktik terbaik) pada 8 halaman, tema gelap dan terang: **0 pelanggaran**.
- Konsol peramban bersih dari galat JavaScript.

**Yang belum bisa saya uji di sini:** peta Google di halaman Profil (sandbox tanpa internet); filter `invert` untuk membuat peta tampak gelap di tema gelap, jadi tolong lihat sendiri dan hapus satu baris `html[data-tema="dark"] .lokasi-peta iframe` di CSS bila hasilnya tidak Anda sukai; serta perilaku di Render sungguhan (`RENDER`, proxy). Kunci pembeda di sana adalah variabel lingkungan `RENDER`, yang menurut dokumentasi Render diisi otomatis.
