# Panduan Tahap 7B — Pencairan Dana Bertahap & Persetujuan Ketua Panitia

## Alur baru
1. **Bendahara Kegiatan** (anggota panitia yang ditunjuk) mengajukan permintaan pencairan dana tiap tahap.
2. **Ketua Panitia** menyetujui (atau mengembalikan dengan alasan).
3. **Bagian Keuangan** (bendahara pesantren) mencairkan dan memilih kas/rekening sumbernya.
4. **Pengeluaran** hanya dapat dicatat/diajukan oleh Bendahara Kegiatan, disetujui **Ketua Panitia** saja (tanpa verifikasi Bagian Keuangan). Jika melebihi anggaran/dana, tetap ke Pimpinan. Bagian Keuangan tetap dapat melihat semuanya dan membatalkan transaksi yang keliru.
5. **Batas belanja**: pengeluaran tidak dapat diajukan melebihi dana yang sudah dicairkan.
6. Perubahan RAB tetap lewat versi baru → Bagian Keuangan → Pimpinan (tidak berubah).

## Aturan pencairan
- Hanya untuk kegiatan Aktif dengan RAB disetujui.
- Total semua pencairan (cair + sedang diproses) tidak boleh melebihi **total RAB berlaku** dan tidak boleh melebihi **dana yang sudah diterima & diverifikasi**.
- Pencairan tidak mengubah saldo kas; saldo kas berkurang saat pengeluaran disetujui (agar tidak terhitung dua kali).
- Orang yang sama tidak boleh mengajukan sekaligus menyetujui/mencairkan.
- LPJ tidak dapat diajukan selama masih ada permintaan pencairan yang belum selesai. Ringkasan dana cair vs terpakai tampil di LPJ.

## Cara memasang
1. Tutup aplikasi, ekstrak `keuangan_kegiatan_tahap7b.zip` dengan **Replace**.
2. Jalankan **uji.bat** sampai **OK**, lalu **jalankan.bat** (izin baru dipasang otomatis untuk peran Panitia dan Bagian Keuangan).

## Persiapan untuk kegiatan yang sudah ada
- Buka kegiatan → bagian **Panitia** → klik **Jadikan bendahara** pada anggota yang bertugas (atau centang saat menambah anggota). Bendahara harus anggota panitia, bukan Ketua.
- Kegiatan lama yang sudah punya pengeluaran: ajukan pencairan dulu agar pengeluaran bisa diajukan.

## Skenario uji
1. Panitia (bendahara): kegiatan → **Pencairan Dana** → Ajukan pencairan → Simpan → buka → **Ajukan ke Ketua Panitia**.
2. Ketua Panitia: lihat tugas di Beranda → **Setujui**.
3. Bagian Keuangan: **Cairkan dana** (pilih kas).
4. Bendahara: catat pengeluaran lebih kecil dari dana cair → ajukan → Ketua menyetujui → terverifikasi.
5. Coba pengeluaran melebihi dana cair → ditolak dengan penjelasan angka.
6. Coba Bagian Keuangan menyetujui pengeluaran → tidak ada tombolnya.

## Berikutnya (Tahap 7C)
Uang muka (panjar) dengan kwitansi penerimaan, pertanggungjawaban uang muka, dan kwitansi pengeluaran (PDF ber-kop, ada terbilang).
