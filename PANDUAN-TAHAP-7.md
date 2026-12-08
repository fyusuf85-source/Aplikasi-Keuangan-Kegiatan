# Panduan Tahap 7 — Pengujian Akhir & Penguatan Keamanan

## Yang baru
1. **Pembatasan login**: 5 kali salah kata sandi untuk satu nama pengguna → akun diblokir sementara 15 menit (pesan jelas di layar, tercatat di Log Aktivitas sebagai "login_dikunci"). Login berhasil menghapus hitungan.
2. **Pengamanan tambahan**: header keamanan, cookie aman dan HTTPS paksa otomatis aktif saat dipasang di server; aplikasi menolak berjalan di server bila kunci rahasia belum diganti. Di komputer Bapak/Ibu tidak ada yang berubah.
3. **Siap PostgreSQL**: di server cukup isi variabel lingkungan (dibahas di Tahap 8); di komputer tetap SQLite.
4. **Uji keliling**: pengujian otomatis membuka SEMUA halaman sebagai tiap peran (Administrator, Panitia, Keuangan, Pimpinan, Panitia lain), semua laporan PDF/Excel, memastikan tidak ada halaman error, halaman wajib login, berkas bukti tidak bisa dibuka panitia lain, dan perlindungan CSRF.
5. **Perbaikan kecil** dari pemeriksaan kode: warna label status LPJ "Disahkan", catatan perubahan kop kini menyimpan nilai sebelum & sesudah, dokumen pendukung tidak bisa ditambah/dihapus saat LPJ sedang diproses.

## Cara memasang
1. Tutup aplikasi. Ekstrak `keuangan_kegiatan_tahap7.zip` ke folder lama, pilih **Replace / Timpa semua**.
2. Klik dua kali **uji.bat**, tunggu sampai tertulis **OK** (ini pengujian terbesar; bisa beberapa menit).
3. Klik dua kali **jalankan.bat**.

Bila uji.bat menampilkan **FAIL/ERROR**, foto/screenshot bagian bawah layar dan kirim ke saya. Saya belum bisa menjalankan Django di tempat saya, jadi uji.bat Bapak/Ibu adalah pengujian pertama untuk Tahap 5, 6A, 6B, dan 7; kemungkinan ada beberapa perbaikan kecil.

## Uji manual keseluruhan (±30 menit)
1. Salah kata sandi 5 kali → muncul pesan diblokir. Masuk dengan akun lain tetap bisa.
2. Satu siklus penuh: buat kegiatan → RAB → setujui → sumber dana → penerimaan → pengeluaran → LPJ → sahkan.
3. Unduh PDF LPJ dan semua laporan; cek angka sama antar-halaman.
4. Login sebagai Panitia lain: pastikan tidak melihat kegiatan yang bukan miliknya.
5. Cek menu Log Aktivitas: semua langkah di atas tercatat.
