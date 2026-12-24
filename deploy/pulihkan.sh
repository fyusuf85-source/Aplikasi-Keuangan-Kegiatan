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
gzip -t "$DB" || { echo "Cadangan database rusak."; exit 1; }
tar -tzf "$MEDIA" >/dev/null || { echo "Cadangan media rusak."; exit 1; }
set -a; . "$ENV"; set +a
[ -n "${DB_NAME:-}" ] && [ -n "${DB_USER:-}" ] && [ -n "${DB_HOST:-}" ] && [ -n "${DB_PASSWORD:-}" ] || { echo "Konfigurasi database tidak lengkap."; exit 1; }
export MYSQL_PWD="$DB_PASSWORD"
DB_ARGS=(-u "$DB_USER" -h "$DB_HOST")
TS="${1#db-}"
TS="${TS%.sql.gz}"
CHECKSUM="$DIR/sha256-$TS.txt"
if [ -f "$CHECKSUM" ]; then
  (cd "$DIR" && sha256sum -c "$(basename "$CHECKSUM")")
else
  echo "Peringatan: checksum tidak tersedia untuk cadangan lama; lanjut hanya setelah verifikasi manual." >&2
fi
echo "Data saat ini akan DIGANTI dengan cadangan:"; echo "  $DB"; echo "  $MEDIA"
read -rp "Ketik YA (huruf besar) untuk melanjutkan: " J
[ "$J" = "YA" ] || { echo "Dibatalkan."; exit 1; }
/usr/local/bin/keuangan-cadangkan   # cadangan keselamatan sebelum memulihkan
systemctl stop keuangan
# User aplikasi biasanya hanya memiliki hak pada databasenya sendiri;
# kosongkan tabel tanpa DROP/CREATE DATABASE yang membutuhkan hak global.
mysql "${DB_ARGS[@]}" "$DB_NAME" -N -e "SELECT 'SET FOREIGN_KEY_CHECKS=0;'; SELECT CONCAT('DROP TABLE IF EXISTS `', table_name, '`;') FROM information_schema.tables WHERE table_schema = DATABASE() AND table_type='BASE TABLE'; SELECT 'SET FOREIGN_KEY_CHECKS=1;'" \
  | mysql "${DB_ARGS[@]}" "$DB_NAME"
gunzip -c "$DB" | mysql "${DB_ARGS[@]}" "$DB_NAME"
rm -rf "$APP/media"
tar -xzf "$MEDIA" -C "$APP"
chown -R keuangan:keuangan "$APP/media"
systemctl start keuangan
echo "Pemulihan selesai."
