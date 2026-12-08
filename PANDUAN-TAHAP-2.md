# Panduan Tahap 2 — Kegiatan, RAB, Persetujuan, Notifikasi

## Cara memperbarui dari Tahap 1 (data uji Anda tetap aman)
1. Tutup jendela hitam `jalankan.bat` jika sedang berjalan.
2. Ekstrak ZIP Tahap 2 ke **folder yang sama** dengan Tahap 1 (misalnya `C:\keuangan_kegiatan`). Jika Windows bertanya, pilih **Ganti file yang ada (Replace)**. Folder `venv` dan file `db.sqlite3` tidak ada di ZIP, jadi tidak tertimpa.
3. Klik dua kali **uji.bat**. Di bagian akhir harus tertulis `OK`.
4. Klik dua kali **jalankan.bat**, lalu buka `http://127.0.0.1:8000`.

## Yang baru
- **Kegiatan**: kode otomatis (KGT-2026-001 dst.), jenis, unit, ketua, panitia, tanggal, lokasi, status. Panitia hanya melihat kegiatan yang ia buat, ketuai, atau menjadi anggotanya. Keuangan, Pimpinan, dan Administrator melihat semua.
- **RAB per kegiatan** dengan banyak versi: rincian per kategori belanja (uraian, volume, satuan, harga satuan), jumlah dan total dihitung otomatis oleh server.
- **Alur**: Panitia ajukan → Keuangan mulai periksa → teruskan atau kembalikan → Pimpinan setujui, tolak, atau kembalikan. Kembalikan dan Tolak wajib beralasan. Semua langkah tercatat di riwayat.
- **Pemisahan tugas**: yang mengajukan tidak bisa memeriksa/menyetujui RAB-nya sendiri; yang memeriksa tidak bisa menyetujui RAB yang diperiksanya.
- **Revisi**: RAB yang sudah disetujui terkunci. Untuk mengubah, Panitia membuat *versi baru* (salinan). Versi lama tetap berlaku sampai versi baru disetujui, lalu otomatis berstatus "Digantikan".
- **Notifikasi** di dalam aplikasi (ikon 🔔), dan daftar **Menunggu tindakan Anda** di Beranda.
- **Cetak RAB**: tombol "Cetak / Simpan PDF" membuka halaman siap cetak. Di jendela cetak browser pilih printer "Simpan sebagai PDF". Kop dan logo resmi akan dipasang pada tahap laporan.

## Skenario uji yang disarankan
Siapkan 4 akun (menu Pengguna): satu Panitia (mis. `panitia1`), satu Bagian Keuangan, satu Pimpinan. Lalu:
1. Login **Panitia** → Kegiatan & RAB → Kegiatan Baru → simpan. Buka kegiatan → **Buat RAB** → isi beberapa baris rincian → Simpan → **Ajukan untuk diperiksa**.
2. Login **Keuangan** → Beranda menampilkan tugas dan 🔔 bertanda. Buka RAB → **Mulai pemeriksaan** → coba **Kembalikan** tanpa alasan (harus ditolak sistem) → kembalikan dengan alasan.
3. Login **Panitia** → lihat notifikasi, perbaiki rincian, ajukan lagi.
4. Keuangan memeriksa dan **Teruskan ke Pimpinan**. Login **Pimpinan** → **Setujui**.
5. Login **Panitia** → kegiatan sekarang berstatus Aktif, RAB terkunci. Coba **Buat Revisi RAB** → versi 2 berisi salinan versi 1.
6. Login Panitia lain (yang bukan anggota) → kegiatan tadi tidak terlihat sama sekali.
7. Login **Administrator** → Log Aktivitas mencatat semua langkah di atas.
