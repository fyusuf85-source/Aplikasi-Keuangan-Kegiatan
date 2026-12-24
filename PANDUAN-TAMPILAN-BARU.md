# Pembaruan tampilan dan navigasi

Tampilan menggunakan warna hijau zamrud, aksen emas, kartu ringkasan, dan
navigasi berkelompok. Form rincian RAB menampilkan baris sebagai kartu pada
layar kecil. Aset Bootstrap dan Chart.js disertakan secara lokal.

Pusat Tugas menampilkan pekerjaan dari alur persetujuan yang sudah ada.
Pencarian mencakup kegiatan, RAB berdasarkan nama atau kode kegiatan, dan
pengeluaran berdasarkan nomor bukti atau nama kegiatan. Hasil dibatasi
20 per kelompok. Grafik mengikuti tahun anggaran yang dipilih. Jika semua
tahun dipilih, grafik menampilkan enam bulan terakhir.

## Menjalankan di Windows

Jalankan jalankan.bat seperti biasa. Perubahan ini tidak menambah migrasi
database. Tutup dan jalankan ulang proses aplikasi jika masih memakai
versi sebelumnya. Gunakan muat ulang penuh pada browser jika CSS lama tersimpan.

## Server yang sudah terpasang

Skrip pemasangan baru menyediakan lokasi /static/ dan skrip pembaruan
menjalankan collectstatic. Untuk server lama, pastikan konfigurasi nginx
aplikasi memiliki lokasi /static/ dengan alias /opt/keuangan/staticfiles/.
Setelah memperbarui aplikasi, pengelola dapat memeriksa konfigurasi nginx
dan memuat ulang nginx sesuai prosedur operasional setempat.
