#!/usr/bin/env bash
# Memulihkan data dari cadangan:
#   sudo keuangan-pulihkan db-20261119-0215.sql.gz media-20261119-0215.tar.gz
# (nama berkas dicari di /var/backups/keuangan). SEMUA data saat ini akan DIGANTI.
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Jalankan dengan sudo."; exit 1; }
[ $# -eq 2 ] || { echo "Cara pakai: keuangan-pulihkan <berkas-db.sql.gz> <berkas-media.tar.gz>"; exit 1; }
ENV=/etc/keuangan.env; APP=/opt/keuangan; DIR=/var/backups/keuangan
DB="$DIR/$(basename "$1")"; MEDIA="$DIR/$(basename "$2")"
[ -f "$DB" ] && [ -f "$MEDIA" ] || { echo "Berkas cadangan tidak ditemukan di $DIR"; exit 1; }
set -a; . "$ENV"; set +a
echo "Data saat ini akan DIGANTI dengan cadangan:"; echo "  $DB"; echo "  $MEDIA"
read -rp "Ketik YA (huruf besar) untuk melanjutkan: " J
[ "$J" = "YA" ] || { echo "Dibatalkan."; exit 1; }
/usr/local/bin/keuangan-cadangkan   # cadangan keselamatan sebelum memulihkan
systemctl stop keuangan
mysql -e "DROP DATABASE \`$DB_NAME\`; CREATE DATABASE \`$DB_NAME\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
gunzip -c "$DB" | mysql "$DB_NAME"
rm -rf "$APP/media"
tar -xzf "$MEDIA" -C "$APP"
chown -R keuangan:keuangan "$APP/media"
systemctl start keuangan
echo "Pemulihan selesai."
