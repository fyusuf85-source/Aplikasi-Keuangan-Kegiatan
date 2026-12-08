# Panduan Tahap 3 — Sumber Dana, Penerimaan, Kas & Rekening

## Yang baru
- **Sumber Dana per kegiatan**: pasang sumber dana pada kegiatan, isi rencana nominal, lihat saldo tiap sumber.
- **Penerimaan dana**: catat, lampirkan bukti (JPG/PNG/PDF, maks. 5 MB; foto besar diperkecil otomatis), ajukan, diverifikasi Bagian Keuangan, cetak tanda terima.
- **Kas & Mutasi**: saldo kas tunai & rekening, mutasi, pemindahan dana antar kas, rekonsiliasi.

## Cara memasang pembaruan
1. Tutup jendela aplikasi yang sedang berjalan (jika ada).
2. Ekstrak `keuangan_kegiatan_tahap3.zip` ke folder aplikasi yang lama, pilih **Replace / Timpa semua**. Data Anda aman (file database tidak ada di dalam ZIP).
3. Klik dua kali **uji.bat**. Tunggu sampai tertulis **OK**. (Pertama kali akan memasang komponen Pillow, perlu internet.)
4. Klik dua kali **jalankan.bat**, buka http://127.0.0.1:8000

## Skenario uji (±15 menit)
1. Masuk sebagai **Panitia** → buka sebuah kegiatan → **Sumber Dana** → pasang "Infak" dengan rencana Rp 5.000.000.
2. Klik **Catat penerimaan**: isi pemberi, nominal 1.000.000, metode Tunai, kas Kas Tunai, lampirkan satu PDF/foto → **Simpan & ajukan verifikasi**.
3. Keluar, masuk sebagai **Bagian Keuangan** → Beranda → buka tugas → **Verifikasi**. Coba juga **Kembalikan** tanpa alasan (harus ditolak).
4. Kembali sebagai Panitia: lihat saldo sumber dana bertambah; buka penerimaan → **Cetak tanda terima**.
5. Sebagai Keuangan: **Kas & Mutasi** → pindahkan Rp 300.000 dari Kas Tunai ke Rekening Bank; pastikan total saldo tidak berubah dan total penerimaan tetap.
6. Di halaman mutasi kas, catat **rekonsiliasi** dengan saldo nyata yang berbeda; selisih harus tampil merah.
7. Masuk sebagai Panitia lain (bukan anggota kegiatan) → kegiatan tersebut tidak boleh terlihat.

## Keputusan yang saya ambil (mohon dikoreksi bila kurang cocok)
- Pemisahan tugas: yang menginput penerimaan tidak boleh memverifikasinya.
- Penerimaan tunai hanya ke kas tunai, transfer hanya ke rekening bank.
- Penerimaan terverifikasi tidak bisa diedit; hanya bisa **dibatalkan** dengan alasan (dan ditolak bila saldo akan negatif).
- Sumber dana yang sudah punya penerimaan tidak bisa dilepas.
- Saldo awal & jenis kas terkunci setelah ada transaksi.
- Pemindahan antar kas bukan penerimaan/pengeluaran.

Setelah mencoba, kirimkan hasil **uji.bat** (bagian akhir) dan kabari "semua lancar" atau kendala yang muncul. Berikutnya: Tahap 4 (Pengeluaran).
