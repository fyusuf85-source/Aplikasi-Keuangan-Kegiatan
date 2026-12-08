# Tahap 9 - Template RAB, Cadangan di Luar Server, Portal, Tutup Buku, dan Standar Baku RAB

Paket ini sudah mencakup semua tahap sebelumnya (sampai 8D). Cukup pasang yang ini.

---
## A. Template RAB (di dalam aplikasi)

Untuk kegiatan yang berulang (wisuda, pengajian akbar, lomba), rincian RAB tidak perlu disusun dari nol.

**Membuat template**
1. Buka RAB yang sudah baik (boleh yang sudah disetujui). Di bawah daftar rincian ada kotak **Simpan sebagai template**.
2. Isi nama (mis. "Wisuda Santri"), pilih jenis kegiatan bila perlu, lalu klik **Simpan**.
3. Yang tersimpan: kategori, seksi, uraian, volume, satuan, harga, keterangan, dan persen dana tak terduga. Baris dana tak terduga otomatis tidak ikut disimpan, nanti dibuat ulang dari persennya.

**Memakai template**
1. Buat RAB di kegiatan baru, lalu klik **Isi / Ubah Rincian**.
2. Di bagian atas ada kotak **Pakai template RAB**. Pilih template, lalu **Pakai template**. Semua item ditambahkan.
3. Sesuaikan volume dan harga dengan kegiatan baru, lalu simpan.

**Mengelola:** menu **Template RAB** di sisi kiri (untuk Panitia dan Administrator). Template bisa dilihat semua yang berhak menyusun RAB. Menghapus hanya bisa dilakukan pembuatnya atau Administrator. RAB yang sudah dibuat dari template tidak terpengaruh saat template dihapus.

**Perlu dijalankan:** `jalankan.bat` (membuat tabel baru otomatis). Di server: `deploy/perbarui.sh`.

---
## B. Cadangan di luar server

Cadangan harian (pukul 02:15) tersimpan di server yang sama. Jika VPS rusak atau hilang, cadangannya ikut hilang. Fitur ini menyalin cadangan terbaru ke tempat lain **setiap hari pukul 03:30**, dalam keadaan **terenkripsi** (AES-256) sehingga aman walau disimpan di layanan awan.

**Pemasangan (di server, setelah pasang_server.sh):**
```
sudo bash deploy/pasang_cadangan_luar.sh
```
Jawab pertanyaannya. Skrip akan membuat **kunci enkripsi** dan menampilkannya SEKALI. **Simpan kunci itu di tempat aman di luar server** (password manager atau dicetak). Tanpa kunci, cadangan luar tidak bisa dibuka.

**Pilihan tempat penyimpanan**
1. **rclone** (Google Drive, OneDrive, Dropbox): paling mudah. Gunakan akun lembaga khusus, bukan akun pribadi.
2. **rsync** ke server lain lewat SSH.
3. **folder** lain di server ini (mis. disk tambahan). Ini kurang aman dibanding dua pilihan di atas.

**Menghubungkan Google Drive (sekali saja)**
1. Di komputer Windows, unduh rclone dari rclone.org/downloads, ekstrak, lalu buka Command Prompt di foldernya dan jalankan: `rclone authorize "drive"`. Browser terbuka, login dengan akun Google lembaga, setujui. Command Prompt lalu menampilkan teks panjang berbentuk `{"access_token":...}`. Salin seluruhnya.
2. Di server: jalankan `sudo rclone config`, lalu jawab:
   - `n` (remote baru), nama: `gdrive`
   - Storage: ketik `drive` (atau pilih nomor "Google Drive")
   - client_id dan client_secret: kosongkan (Enter)
   - scope: `1` (full access)
   - service_account_file: kosongkan; Edit advanced config: `n`
   - Use auto config: **`n`**
   - Saat diminta `config_token`: tempel teks dari langkah 1
   - Configure as Shared Drive: `n`; lalu `y` untuk menyimpan, dan `q` untuk keluar
3. Jalankan `sudo bash deploy/pasang_cadangan_luar.sh`, pilih 1, lalu isi tujuan `gdrive:cadangan-keuangan`.

**Memeriksa:** `cat /var/log/keuangan-luar.status` (baris terakhir harus "OK" dan tanggalnya hari ini). Jika ada "GAGAL", penyebabnya tertulis di baris itu.

**Memulihkan dari cadangan luar (bila server hilang)**
1. Pasang server baru (pasang_server.sh), lalu pasang kunci enkripsi yang Anda simpan ke `/etc/keuangan-luar.key` dan buat `/etc/keuangan-luar.conf` (atau jalankan pasang_cadangan_luar.sh lalu timpa isi kunci).
2. Unduh dua berkas `db-....sql.gz.enc` dan `media-....tar.gz.enc` dari tempat penyimpanan.
3. Buka: `sudo keuangan-salin-luar buka db-....sql.gz.enc /var/backups/keuangan/db-....sql.gz` (lakukan juga untuk berkas media).
4. Pulihkan: `sudo keuangan-pulihkan db-....sql.gz media-....tar.gz` (lihat PANDUAN-TAHAP-8.md).

**Sangat disarankan:** sekali waktu, uji seluruh langkah pemulihan di atas sebelum aplikasi dipakai untuk data sungguhan.

---
## C. Portal aplikasi

Halaman depan berisi kartu pilihan aplikasi. Isinya statis (tanpa database), terpisah dari aplikasi keuangan.

**Mencoba di komputer:** buka folder `portal`, klik dua kali `index.html`.

**Mengubah isi:** buka `portal/aplikasi.js` dengan Notepad. Di sana ada daftar aplikasi (nama, deskripsi, alamat, ikon, status) dan teks judul. Untuk menambah aplikasi, salin satu blok `{ ... }` lalu ubah isinya. Letakkan `logo.png` di folder `portal` jika ingin logo tampil.

**Memasang di server**
1. Siapkan domain portal (mis. `portal.pis.sch.id`) dengan catatan DNS jenis A ke IP server.
2. `sudo bash deploy/pasang_portal.sh` (isi domain dan email). Skrip memasang nginx dan sertifikat HTTPS untuk portal, tanpa mengganggu aplikasi keuangan.
3. Mengubah isi setelah terpasang: ubah `portal/aplikasi.js`, lalu jalankan skrip yang sama lagi.

Penting: alamat di `aplikasi.js` harus diisi alamat aplikasi keuangan yang sebenarnya setelah ditentukan rapat (sekarang contoh `https://keuangan.pis.sch.id`).

Catatan: untuk sekarang tiap aplikasi tetap punya login sendiri. Login satu kali untuk semua aplikasi bisa dikerjakan belakangan.

---
## D. Tutup buku per tahun anggaran

Setelah semua kegiatan pada satu tahun anggaran selesai, buku tahun itu bisa ditutup supaya angkanya tidak berubah lagi.

**Yang terjadi saat ditutup:** semua kegiatan pada tahun itu terkunci. Tidak ada lagi penerimaan, pengeluaran, pencairan, uang muka, perubahan RAB/LPJ, atau unggah lampiran. Kegiatan baru juga tidak bisa dibuat pada tahun yang sudah ditutup. Kas/rekening dan transfer antar kas tidak ikut dikunci karena tidak terikat tahun.

**Langkah (menu Tutup Buku):**
1. Pilih tahun. Halaman menampilkan **daftar yang belum selesai** (kegiatan yang masih berjalan, LPJ belum disahkan, uang muka belum diselesaikan, pengeluaran/penerimaan/pencairan yang masih menunggu). Selama daftar ini ada, buku tidak bisa ditutup.
2. Di bawahnya ada **rekap per kegiatan** (anggaran RAB, dana diterima, realisasi, saldo dana). Klik **Unduh Rekap PDF** dan simpan sebagai arsip.
3. Pimpinan klik **Tutup buku** (catatan boleh diisi). Bagian Keuangan dan Pimpinan mendapat notifikasi.

**Membuka kembali:** hanya Pimpinan, dengan **alasan wajib**. Semua pihak terkait diberi tahu dan tercatat di Log Aktivitas. Tutup lagi setelah koreksi selesai.

**Siapa yang melihat:** Pimpinan (tutup/buka) dan Bagian Keuangan (lihat dan unduh rekap). Administrator dan peran lain bisa diberi izin lewat menu Hak Akses ("Lihat tutup buku"). Izin baru dipasang otomatis oleh `jalankan.bat` (atau `perbarui.sh` di server).

**Catatan:** yang dikunci adalah *tahun anggaran* kegiatan (angka tahun di kode kegiatan, mis. KGT-2026-001), bukan tahun ajaran. Jika pesantren ingin periode lain (mis. Juli sampai Juni), kabari saya.

---
## E. Standar baku penyusunan RAB

Pesantren belum punya format baku, jadi aplikasi kini memakai standar baku internal. Ini standar **buatan aplikasi** (bukan peraturan resmi), disusun mengikuti praktik umum, dan dapat diubah Administrator.

**1. Kode akun baku pada kategori belanja**

| Kode akun | Kategori | Cakupan |
|---|---|---|
| 5.01 | Konsumsi | makan, minum, snack, air mineral peserta/panitia/tamu/rapat |
| 5.02 | Perlengkapan dan peralatan | alat tulis, dekorasi, perlengkapan acara, barang habis pakai |
| 5.03 | Honorarium dan transportasi | honor pembicara/MC/panitia, uang saku, ongkos, BBM |
| 5.04 | Publikasi dan dokumentasi | spanduk, poster, undangan, cetak, foto, video |
| 5.05 | Akomodasi | penginapan peserta/tamu |
| 5.06 | Hadiah dan penghargaan | hadiah lomba, piala, piagam, sertifikat, bingkisan |
| 5.07 | Sewa tempat/sound system | sewa lokasi, tenda, kursi, panggung, sound |
| 5.08 | Lain-lain | belanja yang tidak masuk kategori lain; wajib keterangan jelas |
| 5.99 | Dana tak terduga | cadangan otomatis dari persen RAB |

Kode akun tampil di dropdown kategori, halaman RAB, cetak, dan PDF RAB. Cakupan tampil di Data Master sebagai pedoman penyusun. Jika kelak Bagian Keuangan yayasan memberi daftar akun resmi, cukup ubah kode akun dan nama di **Data Master, Kategori Belanja**. Seluruh RAB otomatis mengikutinya.

**2. Seksi/bidang baku** (menu **Data Master, Seksi Kegiatan**): Acara, Konsumsi, Perlengkapan, Humas dan Publikasi, Dokumentasi, Keamanan, Kesehatan, Transportasi, Akomodasi, Sekretariat, Umum. Pada rincian RAB, seksi dipilih dari daftar (tidak diketik bebas) agar laporan antar kegiatan seragam. Administrator dapat menambah atau menonaktifkan seksi. RAB lama yang sudah memakai seksi lain tetap aman: isiannya dipertahankan.

**3. Satuan baku:** daftar saran satuan lazim diperluas (paket, buah, unit, set, lembar, dus, botol, orang, porsi, hari, malam, kali, bulan, kg, liter, dan lainnya). Satuan tetap boleh diketik jika tidak ada di daftar.

**4. Pedoman penyusunan RAB** muncul sebagai kotak lipat di halaman Isi/Ubah Rincian (kategori, seksi, uraian spesifik, keterangan dasar hitung, satuan, penawaran harga, dan dana tak terduga).

**Belum dikerjakan:** daftar harga standar (mis. nasi kotak, sewa sound system) karena memerlukan data harga dari pesantren. Jika ingin, kirim daftar harga yang lazim dipakai.

**Perlu dijalankan:** `jalankan.bat` (menambah kolom baru dan mengisi kode akun/seksi otomatis, juga pada data lama tanpa menimpa isian Anda).

---
## Cara menguji (tanpa server)
1. `uji.bat`: ada 5 tes baru untuk template RAB (`test_rab_profesional.py`) 10 tes untuk tutup buku (`test_tutup_buku.py`), dan 9 tes untuk standar baku (`test_standar_rab.py`).
2. Coba manual: simpan sebuah RAB sebagai template, buat kegiatan baru, pakai template itu.
3. Buka `portal/index.html` di komputer dan lihat tampilannya, termasuk di HP.
4. Tutup buku: dengan satu tahun yang kegiatannya sudah selesai, coba tutup buku sebagai Pimpinan, lalu cek bahwa kegiatan tidak bisa diubah, lalu coba buka kembali.
