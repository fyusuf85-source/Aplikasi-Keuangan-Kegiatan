#!/usr/bin/env bash
# Menyiapkan salinan cadangan ke luar server. Jalankan (setelah pasang_server.sh):
#   sudo bash deploy/pasang_cadangan_luar.sh
# Aman diulang untuk mengubah pengaturan; kunci enkripsi lama TIDAK diganti.
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Jalankan dengan sudo."; exit 1; }
SUMBER="$(cd "$(dirname "$0")" && pwd)"
CONF=/etc/keuangan-luar.conf
KUNCI=/etc/keuangan-luar.key

echo "Pilih cara menyimpan cadangan di luar server:"
echo "  1) rclone  - Google Drive, OneDrive, Dropbox, dan layanan awan lain (disarankan)"
echo "  2) rsync   - ke server/komputer lain lewat SSH"
echo "  3) folder  - ke folder lain di server ini (mis. disk tambahan)"
read -rp "Ketik 1, 2, atau 3: " P
case "$P" in
  1)
    METODE=rclone
    apt-get install -y rclone >/dev/null
    echo
    echo "Daftar tujuan rclone yang sudah diatur di server ini:"
    rclone listremotes || true
    echo "Jika belum ada, atur dulu lihat PANDUAN-TAHAP-9.md (bagian Google Drive), lalu jalankan skrip ini lagi."
    read -rp "Nama tujuan dan folder, contoh  gdrive:cadangan-keuangan  : " TUJUAN
    ;;
  2)
    METODE=rsync
    apt-get install -y rsync openssh-client >/dev/null
    read -rp "Tujuan SSH, contoh  cadangan@192.0.2.10:/data/cadangan-keuangan  : " TUJUAN
    echo "Pastikan server ini sudah bisa SSH ke tujuan tanpa kata sandi (kunci SSH milik root)."
    ;;
  3)
    METODE=folder
    read -rp "Folder tujuan, contoh  /mnt/disk2/cadangan-keuangan  : " TUJUAN
    ;;
  *) echo "Pilihan tidak dikenal."; exit 1;;
esac
[ -n "$TUJUAN" ] || { echo "Tujuan kosong."; exit 1; }
read -rp "Berapa hari cadangan disimpan di tempat luar? [30]: " HARI
HARI="${HARI:-30}"

if [ ! -f "$KUNCI" ]; then
  openssl rand -base64 33 > "$KUNCI"
  chmod 600 "$KUNCI"
  echo
  echo "================================================================"
  echo " KUNCI ENKRIPSI BARU DIBUAT. SIMPAN ISI KUNCI INI DI TEMPAT AMAN"
  echo " (password manager, atau cetak dan simpan di brankas)."
  echo " TANPA KUNCI INI, CADANGAN DI LUAR SERVER TIDAK BISA DIBUKA."
  echo " Kunci juga tersimpan di server ini: $KUNCI"
  echo "----------------------------------------------------------------"
  cat "$KUNCI"
  echo "================================================================"
  read -rp "Tekan Enter setelah kunci disalin dan disimpan..." _
fi

cat > "$CONF" <<EOT
METODE=$METODE
TUJUAN=$TUJUAN
SANDI_FILE=$KUNCI
SIMPAN_HARI=$HARI
EOT
chmod 600 "$CONF"
install -m 755 "$SUMBER/salin_luar.sh" /usr/local/bin/keuangan-salin-luar
echo "30 3 * * * root /usr/local/bin/keuangan-salin-luar >> /var/log/keuangan-luar.log 2>&1" > /etc/cron.d/keuangan-salin-luar
chmod 644 /etc/cron.d/keuangan-salin-luar

echo
echo "Mencoba menyalin sekarang..."
[ -n "$(ls /var/backups/keuangan/db-*.sql.gz 2>/dev/null)" ] || /usr/local/bin/keuangan-cadangkan
/usr/local/bin/keuangan-salin-luar
echo
echo "Selesai. Salinan otomatis tiap pukul 03:30. Riwayat: /var/log/keuangan-luar.status"
