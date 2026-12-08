# Panduan Tahap 5 — Pengendalian Anggaran

## Yang baru
- **Halaman Kontrol Anggaran** per kegiatan (tombol biru "Kontrol Anggaran" di halaman kegiatan): ringkasan anggaran, realisasi, sisa, dana diterima, saldo dana, serapan, grafik anggaran vs realisasi per kategori, dan grafik dana diterima vs terpakai per sumber.
- **Peringatan otomatis**: kuning mulai **80%** anggaran suatu kategori, merah pada **100%** atau lebih (juga untuk kategori tanpa anggaran, total kegiatan, dan saldo sumber dana negatif).
- **Notifikasi** ke ketua, pembuat transaksi, Bagian Keuangan, dan Pimpinan saat sebuah kategori baru menembus 80% atau 100%.
- **Beranda**: daftar serapan anggaran kegiatan aktif (dengan bar warna) dan grafik penerimaan vs pengeluaran 6 bulan terakhir.

## Cara memasang
1. Tutup jendela aplikasi (jika berjalan).
2. Ekstrak `keuangan_kegiatan_tahap5.zip` ke folder aplikasi lama, pilih **Replace / Timpa semua**.
3. Klik dua kali **uji.bat**, tunggu sampai tertulis **OK**.
4. Klik dua kali **jalankan.bat**, buka http://127.0.0.1:8000

Catatan: grafik memakai Chart.js dari internet (CDN), sama seperti tampilan Bootstrap. Jika komputer tidak terhubung internet, angka dan bar tetap tampil, hanya grafiknya kosong.

## Skenario uji (±15 menit)
Pakai kegiatan yang RAB-nya sudah disetujui dan punya dana terverifikasi.
1. Catat dan verifikasi pengeluaran hingga satu kategori mencapai **80%** → buka **Kontrol Anggaran**: ada peringatan kuning. Cek **Notifikasi** (lonceng di menu) untuk Panitia, Keuangan, dan Pimpinan.
2. Tambah pengeluaran sampai **100%** → peringatan merah dan notifikasi baru.
3. Lanjutkan hingga melebihi anggaran (harus disetujui Pimpinan) → setelah disetujui, bar kategori penuh merah dan sisa anggaran negatif.
4. Buka **Beranda**: bar serapan kegiatan dan grafik 6 bulan tampil sesuai angka.
5. Masuk sebagai Panitia lain (bukan anggota): halaman kontrol kegiatan itu tidak boleh terlihat.

## Keputusan yang saya ambil (mohon dikoreksi bila kurang cocok)
- Ambang peringatan: **80%** dan **100%** (sesuai rancangan). Mudah diubah bila ingin angka lain.
- Serapan dihitung dari pengeluaran **terverifikasi**; pengeluaran yang masih diproses ditampilkan terpisah.
- Beranda menampilkan maksimal 8 kegiatan aktif dengan serapan tertinggi.

Setelah mencoba, kirim hasil **uji.bat** dan kabari "semua lancar" atau kendala yang muncul. Berikutnya: Tahap 6 (laporan, LPJ, PDF dan Excel). Untuk PDF dengan kop resmi, siapkan file logo dan kop (PNG/JPG) agar bisa saya pasang.
