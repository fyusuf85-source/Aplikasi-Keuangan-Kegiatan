# Panduan Tahap 6A — Laporan, PDF & Excel

## Yang baru
Menu baru **Laporan** di sebelah kiri. Sembilan laporan, masing-masing bisa difilter, dipratinjau di layar, lalu diunduh sebagai **PDF** atau **Excel**:
1. Laporan RAB
2. Laporan Penerimaan
3. Laporan Pengeluaran
4. Laporan Realisasi Anggaran
5. Laporan Saldo Kegiatan
6. Laporan per Sumber Dana
7. Laporan per Kategori Belanja
8. Laporan Kas dan Rekening (hanya Bagian Keuangan/Pimpinan/yang punya izin kas)
9. Laporan Perubahan Anggaran (riwayat revisi RAB)

Filter: kegiatan, tahun anggaran, periode tanggal, sumber dana, kategori belanja, dan status (sesuai jenis laporan). Setiap unduhan tercatat di Log Aktivitas. Panitia hanya melihat data kegiatan miliknya.
Laporan ke-10 (LPJ) menyusul di **Tahap 6B** bersama tindak lanjut sisa dana dan arsip dokumen.

## Cara memasang
1. Tutup jendela aplikasi (jika berjalan).
2. Ekstrak `keuangan_kegiatan_tahap6a.zip` ke folder aplikasi lama, pilih **Replace / Timpa semua**.
3. Klik dua kali **uji.bat**. Pertama kali ia memasang komponen baru (ReportLab dan openpyxl), perlu internet. Tunggu sampai tertulis **OK**.
4. Klik dua kali **jalankan.bat**, buka http://127.0.0.1:8000

## Skenario uji (±15 menit)
1. Menu **Laporan** → buka **Laporan Pengeluaran** → pastikan angka sama dengan halaman Pengeluaran kegiatan.
2. Coba filter (kegiatan, periode, sumber dana, kategori) → klik **Terapkan filter**; angka dan total berubah.
3. Klik **Unduh PDF**, buka hasilnya: ada judul, filter yang dipakai, tabel, total, nama pencetak, nomor halaman.
4. Klik **Unduh Excel**: kolom Rupiah dan tanggal terformat, baris header membeku.
5. Coba semua laporan sebagai Bagian Keuangan; lalu sebagai Panitia (Laporan Kas tidak muncul).
6. Panitia lain (bukan anggota kegiatan) melihat laporan kosong untuk kegiatan itu.

## Kop dan logo
Saat ini PDF/Excel memakai kop teks: **PESANTREN IMAM SYAFI'I**. Untuk memasang logo, simpan file logo (PNG atau JPG, lebih baik persegi) dengan nama `logo.png` ke folder `media\kop\` di folder aplikasi (buat foldernya jika belum ada), lalu unduh laporan lagi. Jika kop teks lengkap (alamat, telepon) sudah ada, kirimkan agar saya pasang; di Tahap 6B halaman pengaturan kop akan saya sediakan.

## Keputusan yang saya ambil (mohon dikoreksi bila kurang cocok)
- PDF memakai **ReportLab** (bukan WeasyPrint seperti rancangan awal) karena WeasyPrint sulit dipasang di Windows; hasil cetak tetap A4 landscape.
- Laporan penerimaan/pengeluaran secara bawaan hanya menampilkan transaksi **terverifikasi**; pilih status lain lewat filter.
- Dengan filter sumber dana, laporan pengeluaran menampilkan **bagian yang dibebankan** ke sumber tersebut.
- Pratinjau di layar dibatasi 500 baris; PDF/Excel memuat semua baris.

Setelah mencoba, kirim hasil **uji.bat** dan kabari "semua lancar" atau kendala yang muncul. Berikutnya: Tahap 6B (LPJ, sisa dana, arsip dokumen).
