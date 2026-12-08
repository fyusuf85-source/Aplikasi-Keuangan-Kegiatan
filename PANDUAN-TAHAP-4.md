# Panduan Tahap 4 — Pengeluaran

## Yang baru
- **Catat pengeluaran** per kegiatan: kategori, dibayarkan kepada, nominal, metode (tunai/transfer), kas, bukti nota/kuitansi.
- **Pengeluaran gabungan**: satu pengeluaran boleh dibebankan ke beberapa sumber dana (total harus sama dengan nominal).
- **Kontrol otomatis**: pengeluaran yang melebihi anggaran RAB (per kategori) atau melebihi saldo sumber dana **wajib disetujui Pimpinan**.
- **Dana terbatas**: sumber dana bertanda terbatas hanya bisa dipakai untuk kategori yang diizinkan.
- **Rekap anggaran vs realisasi** per kategori (dengan bar persentase) di halaman Pengeluaran.
- Saldo sumber dana dan saldo kas kini ikut berkurang oleh pengeluaran terverifikasi; mutasi kas memuat pengeluaran.
- Warna menu diperjelas; warna status penerimaan/pengeluaran dilengkapi.

## Cara memasang
1. Tutup jendela aplikasi (jika berjalan).
2. Ekstrak `keuangan_kegiatan_tahap4.zip` ke folder aplikasi lama, pilih **Replace / Timpa semua**.
3. Klik dua kali **uji.bat**, tunggu sampai tertulis **OK** (±4 menit).
4. Klik dua kali **jalankan.bat**, buka http://127.0.0.1:8000

## Skenario uji (±20 menit)
Siapkan: kegiatan dengan RAB yang **sudah disetujui**, sumber dana terpasang, dan penerimaan terverifikasi (misal Rp 1.000.000 tunai).
1. **Panitia** → kegiatan → **Pengeluaran** → *Catat pengeluaran*: kategori yang ada di RAB, nominal di bawah anggaran, lampirkan nota → *Simpan & ajukan*.
2. **Keuangan** → Beranda → buka tugas → **Verifikasi**. Status langsung *Terverifikasi*; saldo sumber dan kas berkurang.
3. Panitia: catat pengeluaran **melebihi anggaran kategori** → setelah Keuangan verifikasi, statusnya *Menunggu persetujuan Pimpinan* (ada catatan merah). **Pimpinan** → *Setujui*.
4. Coba **Kembalikan** tanpa alasan (harus ditolak), lalu dengan alasan; Panitia memperbaiki dan mengajukan ulang.
5. Pasang dua sumber dana, catat pengeluaran gabungan (mis. 12.000 + 8.000 = 20.000), cek kedua sumber berkurang.
6. Pengeluaran terverifikasi → **Cetak bukti pengeluaran**; coba **Batalkan** dengan alasan, saldo kembali.
7. Buka **Kas & Mutasi**: pengeluaran muncul di kolom *Keluar*.
8. Panitia lain (bukan anggota kegiatan) tidak boleh melihat pengeluaran kegiatan tersebut.

## Keputusan yang saya ambil (mohon dikoreksi bila kurang cocok)
- Pengeluaran baru boleh **diajukan** setelah RAB disetujui Pimpinan.
- Anggaran dibandingkan **per kategori belanja** (total RAB kategori tersebut), dihitung dari pengeluaran terverifikasi.
- Melebihi anggaran **atau** saldo sumber dana → persetujuan Pimpinan (sesuai keputusan Anda: semua kelebihan ke Pimpinan, tanpa batas).
- Saldo **kas/rekening tidak boleh negatif** (tidak bisa dilewati Pimpinan); pindahkan dana antar kas dulu.
- Yang menyetujui tidak boleh orang yang menginput atau memverifikasi transaksi itu.
- Dana terbatas dengan kategori tidak diizinkan: **ditolak** (tidak bisa disetujui Pimpinan).
- Sumber dana yang sudah dipakai pengeluaran tidak bisa dilepas dari kegiatan.

Setelah mencoba, kirim hasil **uji.bat** dan kabari "semua lancar" atau kendala yang muncul. Berikutnya: Tahap 5 (pengendalian anggaran & grafik dashboard, peringatan 80%/100%).
