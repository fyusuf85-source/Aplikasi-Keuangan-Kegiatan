# Panduan Tahap 6B — LPJ, Sisa Dana, Arsip Dokumen, Kop & Logo

## Yang baru
- **LPJ** (tombol "LPJ" di halaman kegiatan): disusun otomatis dari RAB, penerimaan, dan pengeluaran. Panitia hanya mengisi ringkasan pelaksanaan dan tindak lanjut sisa dana. Dapat diunduh sebagai PDF (A4) dengan kolom tanda tangan Ketua Panitia, Bagian Keuangan, dan Pimpinan.
- **Alur LPJ**: Panitia ajukan → Bagian Keuangan periksa (atau kembalikan) → Pimpinan sahkan (atau tolak). Orang yang sama tidak boleh menyusun lalu memeriksa/mengesahkan.
- **Tindak lanjut sisa dana** per sumber dana: kembali ke pemberi, setor ke kas, bawa ke kegiatan lain, atau lainnya (wajib keterangan).
- **Arsip Dokumen** (menu kiri): semua bukti, dokumen pendukung, dan LPJ; bisa dicari berdasarkan kegiatan, jenis, tanggal unggah, dan nomor.
- **Kop & Logo** (Data Master): atur 4 baris kop dan unggah logo untuk PDF/Excel.

## Aturan yang dipakai (silakan beri tahu bila ingin diubah)
1. Jumlah semua baris tindak lanjut untuk satu sumber dana harus **sama dengan sisa dana** sumber itu.
2. Setelah LPJ disahkan, setiap tindak lanjut mengurangi saldo sumber dana dan dicatat sebagai uang keluar dari kas/rekening.
3. Dana yang "dibawa ke kegiatan lain" otomatis menjadi **penerimaan terverifikasi** di kegiatan tujuan (kegiatan tujuan harus aktif dan memasang sumber dana yang sama).
4. Selama LPJ diajukan/diperiksa, kegiatan **terkunci** (tidak bisa catat transaksi). Jika LPJ dikembalikan/ditolak, kegiatan aktif lagi.
5. LPJ disahkan → kegiatan **Selesai**, PDF LPJ otomatis tersimpan di Arsip.
6. LPJ tidak bisa diajukan bila masih ada transaksi yang belum final (draft/menunggu verifikasi).

## Cara memasang
1. Tutup aplikasi bila berjalan.
2. Ekstrak `keuangan_kegiatan_tahap6b.zip` ke folder lama, pilih **Replace / Timpa semua**.
3. Klik dua kali **uji.bat**, tunggu sampai tertulis **OK** (database diperbarui otomatis).
4. Klik dua kali **jalankan.bat**, buka http://127.0.0.1:8000

## Skenario uji (±20 menit)
1. Masuk sebagai Panitia, buka kegiatan yang sudah punya penerimaan & pengeluaran terverifikasi → **LPJ** → **Buat LPJ**.
2. Isi ringkasan, lalu isi sisa dana (kolom nominal sudah terisi otomatis sebesar sisa). Pilih tindak lanjut dan kas → **Simpan & ajukan**.
3. Masuk sebagai Bagian Keuangan → LPJ → **Periksa**. Coba juga **Kembalikan** tanpa alasan (harus ditolak).
4. Masuk sebagai Pimpinan → **Sahkan**. Kegiatan menjadi Selesai.
5. Unduh **PDF LPJ**; cek di **Arsip Dokumen** ada berkas LPJ.
6. Cek **Kas & Rekening → Mutasi**: ada baris LPJ-… sebagai uang keluar.
7. Coba "bawa ke kegiatan lain": di kegiatan tujuan muncul penerimaan "Sisa dana KGT-…".
8. **Arsip Dokumen** → pilih kegiatan → **Unggah dokumen pendukung** (SK, surat tugas, dll.).
9. Sebagai Administrator: **Data Master → Kop & Logo**, isi kop dan unggah logo (JPG/PNG maks. 2 MB), lalu unduh PDF laporan untuk melihat hasilnya.
