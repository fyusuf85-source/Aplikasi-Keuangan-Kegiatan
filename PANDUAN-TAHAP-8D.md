# Tahap 8D - Tampilan HP dan Panduan di dalam aplikasi

Paket ini sudah mencakup semua tahap sebelumnya (sampai 8C). Cukup pasang yang ini.

## Yang baru
1. **Menu "Panduan Penggunaan"** (di menu kiri, bagian Akun Saya). Isinya langkah singkat untuk Panitia/Ketua Panitia, Bendahara Kegiatan, Bagian Keuangan, Pimpinan, dan Administrator. Bagian untuk peran Anda otomatis terbuka paling atas. Tombol **Cetak** membuka semua bagian supaya bisa dicetak atau disimpan sebagai PDF lewat printer browser.
2. **Tampilan HP lebih nyaman:** tombol dan kolom isian lebih besar, huruf kolom isian tidak membuat layar membesar sendiri di iPhone, dan judul serta tombol tersusun rapi di layar kecil.
3. **Unggah bukti dari HP:** pilihan file dibatasi ke foto (JPG/PNG) dan PDF, sehingga HP menawarkan kamera atau galeri.

## Cara memasang
Sama seperti sebelumnya: ekstrak ZIP di atas folder lama (jangan hapus `db.sqlite3` dan folder `media`), lalu jalankan `jalankan.bat`. Tidak ada perubahan database pada tahap ini.

## Cara menguji
1. Jalankan `uji.bat`. Halaman Panduan sudah ikut diperiksa oleh tes keliling halaman.
2. Buka aplikasi di HP (satu jaringan Wi-Fi dengan komputer, atau setelah dipasang di server). Coba: buka menu, isi form pengeluaran, unggah foto nota, buka Panduan.
3. Login dengan akun peran berbeda dan pastikan Panduan menampilkan peran masing-masing di paling atas.

Catatan: isi panduan mengikuti alur yang berlaku saat ini. Kalau alur berubah, kabari saya agar teksnya disesuaikan.

## Tambahan: Pengingat otomatis
Aplikasi mengirim notifikasi (lonceng di pojok kanan atas) berawalan "Pengingat:" pada dua keadaan:
1. **Uang muka belum dilaporkan:** mulai 2 hari sebelum batas lapor (7 hari), pada hari batasnya, dan setiap hari setelah terlambat. Penerima: Ketua Panitia dan Bendahara Kegiatan. Kalau sudah terlambat, Bagian Keuangan juga diberi tahu.
2. **LPJ belum diajukan:** kegiatan yang sudah selesai lebih dari 3 hari tetapi LPJ-nya belum diajukan. Penerima: Ketua Panitia dan Bendahara Kegiatan.

Satu pengingat yang sama hanya dikirim sekali per hari per orang, jadi tidak membanjiri.

- **Di komputer sendiri (uji coba):** pengingat dikirim otomatis setiap `jalankan.bat` dijalankan. Bisa juga manual: `python manage.py kirim_pengingat`.
- **Di server:** `pasang_server.sh` memasang jadwal otomatis tiap pukul 07:00 (log di `/var/log/keuangan-pengingat.log`). Untuk server yang sudah terpasang, cukup jalankan `perbarui.sh`: jadwal pengingat dipasang otomatis.
