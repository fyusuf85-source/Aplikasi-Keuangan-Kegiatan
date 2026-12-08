# Panduan Tahap 8 — Pemasangan di VPS (Ubuntu 24.04 + MySQL 8) dan Pencadangan

Server Bapak/Ibu: Ubuntu 24.04, MySQL 8.0.46 → cocok. Aplikasi berjalan sebagai layanan otomatis (hidup lagi sendiri setelah server restart).

## A. Persiapan (sekali saja)
1. **Domain (disarankan).** Buat catatan DNS "A" untuk domain/subdomain (mis. `keuangan.namapesantren.sch.id`) yang mengarah ke **alamat IP VPS**. Minta bantuan penyedia domain bila perlu. Tanpa domain, aplikasi tetap jalan lewat `http://IP-VPS` tetapi **belum terenkripsi (HTTPS)**; sebaiknya pakai domain sebelum dipakai sungguhan, karena kata sandi dan data keuangan lewat jaringan.
2. Pastikan di panel VPS port **22 (SSH), 80 (HTTP), 443 (HTTPS)** terbuka.

## B. Mengirim dan memasang aplikasi
Di komputer Windows, buka **PowerShell** (cari "PowerShell" di menu Start).

1. Kirim ZIP ke server (ganti `IP-VPS`; folder tempat ZIP berada):
   ```
   scp keuangan_kegiatan_tahap8.zip root@IP-VPS:/root/
   ```
2. Masuk ke server:
   ```
   ssh root@IP-VPS
   ```
   (bila memakai pengguna lain, ganti `root` dengan nama penggunanya dan tambahkan `sudo` di depan perintah di bawah)
3. Di server, ketik satu per satu:
   ```
   apt-get update && apt-get install -y unzip
   unzip keuangan_kegiatan_tahap8.zip -d /root/
   cd /root/keuangan_kegiatan
   bash deploy/pasang_server.sh
   ```
4. Skrip akan bertanya: **domain** (kosongkan jika belum ada), **email** (untuk sertifikat HTTPS), lalu **nama pengguna dan kata sandi Administrator**. Gunakan kata sandi yang panjang dan unik. Proses ±5–10 menit.
5. Selesai: buka alamat yang ditampilkan di akhir. Masuk memakai akun Administrator, lalu buat akun lain di menu Pengguna.

Yang dilakukan skrip otomatis: memasang paket, membuat database MySQL (utf8mb4) dan pengguna khusus, kunci rahasia acak (disimpan di `/etc/keuangan.env`), layanan `keuangan` (gunicorn), nginx, sertifikat HTTPS gratis (Let's Encrypt, bila ada domain), dan cadangan harian.

## C. Pencadangan
- **Otomatis tiap hari pukul 02:15**: database dan semua berkas bukti, tersimpan di `/var/backups/keuangan`, disimpan 14 hari terakhir.
- **Manual kapan saja**: `sudo keuangan-cadangkan`
- **PENTING — salin cadangan ke luar server.** Cadangan yang hanya ada di VPS ikut hilang jika VPS rusak. Seminggu sekali unduh isi `/var/backups/keuangan` ke komputer/flashdisk, mis. dari PowerShell:
  ```
  scp "root@IP-VPS:/var/backups/keuangan/*" D:\CadanganKeuangan\
  ```
  (atau pakai WinSCP). Aktifkan juga fitur *snapshot/backup* di panel penyedia VPS bila tersedia.

## D. Memulihkan data
```
ls /var/backups/keuangan
sudo keuangan-pulihkan db-20261119-0215.sql.gz media-20261119-0215.tar.gz
```
Ketik `YA` untuk konfirmasi. Skrip membuat cadangan keselamatan lebih dulu, lalu mengganti seluruh data dengan cadangan itu. **Coba latihan pemulihan sekali** sebelum dipakai sungguhan (idealnya di VPS cadangan).

## E. Memasang versi baru nanti
```
scp keuangan_kegiatan_tahapXX.zip root@IP-VPS:/root/
ssh root@IP-VPS
rm -rf /root/keuangan_baru && unzip keuangan_kegiatan_tahapXX.zip -d /root/keuangan_baru
cd /root/keuangan_baru/keuangan_kegiatan
bash deploy/perbarui.sh
```
Data tidak berubah; skrip mencadangkan dulu, memperbarui tabel otomatis, lalu menghidupkan ulang.

## F. Perintah berguna
| Keperluan | Perintah |
|---|---|
| Status aplikasi | `systemctl status keuangan` |
| Hidupkan ulang | `systemctl restart keuangan` |
| Lihat pesan galat | `journalctl -u keuangan -n 50 --no-pager` |
| Lihat pesan nginx | `tail -n 30 /var/log/nginx/error.log` |
| Lihat log cadangan | `tail /var/log/keuangan-cadangan.log` |

## G. Saran keamanan server (sangat dianjurkan)
1. **Aktifkan firewall** (jalankan urut, jangan lewatkan baris pertama agar tidak terkunci):
   ```
   ufw allow OpenSSH && ufw allow 'Nginx Full' && ufw enable
   ```
2. **Pasang pembaruan keamanan otomatis**: `apt-get install -y unattended-upgrades`
3. **Jangan membagikan** akses `root` ke banyak orang; cukup 1–2 orang pengurus teknis. Pakai kata sandi SSH yang kuat atau kunci SSH.
4. Data lama dari uji coba di komputer **tidak ikut** ke server (server mulai bersih, sesuai keputusan Bapak/Ibu). Atur ulang Kop & Logo, Sumber Dana, Kas/Rekening, dan akun pengguna di server.
5. Setelah terpasang, jalankan **semua skenario uji** (Tahap 7/7B/7C) sekali di server sebelum dipakai nyata.

## H. Bila ada masalah
Kirim ke saya hasil perintah `journalctl -u keuangan -n 50 --no-pager` (tangkapan layar) dan, bila halaman tidak terbuka, `tail -n 30 /var/log/nginx/error.log`.
