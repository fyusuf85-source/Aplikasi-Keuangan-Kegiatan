# Panduan Tahap 8B — RAB yang Lebih Profesional

## Yang baru
1. **PDF RAB resmi** (tombol **Unduh PDF Resmi** di halaman RAB): ber-kop sesuai pengaturan Kop & Logo, ada nomor RAB (`RAB-KGT-2026-001-v1`), identitas kegiatan, rincian anggaran, rekap per kategori dengan persentase, rencana sumber dana, catatan, dan 4 kolom tanda tangan: Ketua Panitia, Bendahara Kegiatan, Bagian Keuangan, Pimpinan. RAB yang belum disetujui diberi tanda "DRAFT" di PDF.
2. **Kolom Keterangan per item** (mis. "2 hari x 50 orang"); ikut tampil di halaman, cetak, dan PDF, serta ikut tersalin ke versi revisi.
3. **Salin RAB dari kegiatan lain**: di halaman "Isi / Ubah Rincian" ada kotak pilihan RAB kegiatan lain (yang Anda berhak melihatnya). Item **ditambahkan** ke RAB Anda, lalu sesuaikan volume dan harga. Cocok untuk kegiatan rutin tahunan.
4. **Perbandingan versi** (tombol di RAB versi 2 dst.): tabel item Baru / Berubah / Dihapus / Tetap dengan selisih rupiah. Memudahkan Pimpinan melihat apa yang direvisi.

## Cara memasang (di komputer)
Ekstrak ZIP dengan **Replace**, jalankan **uji.bat** sampai **OK** (kolom baru dibuat otomatis), lalu **jalankan.bat**.
Di server: `bash deploy/perbarui.sh` (lihat Panduan Tahap 8).

## Skenario uji
1. Buat RAB, isi beberapa item dengan Keterangan, simpan. Unduh **PDF Resmi**, cek kop, tabel, dan tanda tangan.
2. Buat kegiatan kedua → buat RAB → di halaman rincian pilih RAB kegiatan pertama → **Salin item**.
3. Setujui RAB (Panitia → Keuangan → Pimpinan). Buat **versi revisi**, ubah volume, hapus satu item, tambah satu item, ajukan.
4. Masuk sebagai Pimpinan → buka RAB versi 2 → **Bandingkan dengan versi sebelumnya**.

## Tambahan (Tahap 8C): semuanya sudah dibuat
5. **Seksi/bidang per item** (mis. Konsumsi, Acara, Humas): isi pada kolom "Seksi/bidang" (ada saran pilihan, boleh ketik sendiri). Di PDF RAB muncul kolom Seksi dan tabel **Rekapitulasi per Seksi/Bidang** (jumlah dan persen), berguna untuk membagi tanggung jawab.
6. **Dana tak terduga otomatis**: di bagian Catatan pada halaman rincian, isi **Dana tak terduga (%)** (0–20%). Sistem menambah satu baris otomatis (kategori "Dana tak terduga") sebesar persen itu dari subtotal; ikut masuk total RAB, batas pencairan, dan pengendalian anggaran. Pemakaiannya dicatat pada pengeluaran dengan memilih kategori "Dana tak terduga"; bila melebihi, tetap perlu persetujuan Pimpinan. Persen ikut terbawa ke versi revisi.
7. **Lampiran RAB** (penawaran harga, proposal, dll.): di halaman RAB, bagian "Lampiran RAB" → unggah JPG/PNG/PDF maks. 5 MB. Hanya dapat ditambah/dihapus saat RAB masih draft/direvisi; setelah itu jadi arsip. Daftar lampiran ikut tercetak di PDF RAB dan tersimpan di Arsip Dokumen.

### Skenario uji tambahan
1. Isi Seksi pada beberapa item → unduh PDF → cek rekap per seksi.
2. Isi Dana tak terduga 10% → simpan → lihat baris otomatis dan total naik 10%. Ubah ke 0% → baris hilang.
3. Unggah penawaran sebagai lampiran, ajukan RAB, pastikan lampiran tak bisa dihapus lagi.
4. Setujui RAB, catat pengeluaran kategori "Dana tak terduga".
