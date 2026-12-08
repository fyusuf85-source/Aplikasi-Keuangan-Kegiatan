# Panduan Tahap 1 — Aplikasi Keuangan Kegiatan Pesantren Imam Syafi'i

## Isi Tahap 1
- Login dan keluar, ganti kata sandi sendiri
- Pengguna dengan 4 peran (Administrator, Panitia, Bagian Keuangan, Pimpinan)
- Hak akses yang dapat diatur lewat matriks centang
- Data master: Sumber Dana (termasuk aturan dana terbatas), Kategori Belanja, Kas & Rekening, Jenis Kegiatan, Unit/Bidang
- Log aktivitas (siapa, kapan, apa yang berubah)
- Data awal sesuai keputusan Anda: 8 kategori belanja, 9 sumber dana, 6 jenis kegiatan, 1 kas tunai, 1 rekening bank

## Cara memasang (sekali saja)
1. Ekstrak file ZIP ini ke folder biasa, misalnya `C:\keuangan_kegiatan` (jangan dijalankan dari dalam ZIP).
2. Klik dua kali **setup.bat**. Komputer harus terhubung internet.
3. Di bagian akhir, buat akun Administrator: ketik nama pengguna, email (boleh dikosongkan), lalu kata sandi dua kali. Saat mengetik kata sandi layar tidak menampilkan apa-apa, itu normal.

## Cara menjalankan (setiap kali dipakai)
1. Klik dua kali **jalankan.bat**.
2. Buka Chrome atau Edge, ketik alamat `http://127.0.0.1:8000`.
3. Login dengan akun Administrator tadi.
4. Untuk berhenti, tutup jendela hitamnya.

## Cara menjalankan pengujian otomatis
Klik dua kali **uji.bat**. Di bagian akhir harus tertulis `OK`.

## Yang perlu dicoba
1. Login sebagai Administrator, lalu buka menu **Data Master**: lihat data awal, coba tambah, ubah, dan nonaktifkan satu kategori.
2. Buka **Pengguna** dan buat 3 akun contoh: satu Panitia, satu Bagian Keuangan, satu Pimpinan.
3. Keluar, login sebagai Panitia: menu Data Master tidak boleh muncul. Coba ketik langsung `http://127.0.0.1:8000/master/sumber-dana/`, harus muncul "Akses ditolak".
4. Login lagi sebagai Administrator, buka **Hak Akses**, beri Panitia izin "Kelola data master", simpan, lalu cek login Panitia lagi.
5. Buka **Log Aktivitas**: semua langkah di atas harus tercatat.

## Catatan
- Aplikasi memakai internet hanya untuk memuat tampilan (Bootstrap). Tanpa internet halaman tetap terbuka tetapi tampilannya polos.
- Database uji coba ada di file `db.sqlite3` di folder ini. Jangan dihapus jika ingin menyimpan data uji.
- Akun yang dibuat saat uji coba hanya untuk latihan. Saat dipasang di VPS, database dibuat baru dan bersih.
- Kas & rekening contoh dan nomor rekening belum diisi: isi sendiri di menu Kas & Rekening.
