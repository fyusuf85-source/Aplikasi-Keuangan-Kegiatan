#!/usr/bin/env bash
# Cadangan database + berkas bukti. Otomatis tiap hari 02:15; juga bisa dijalankan manual:
#   sudo keuangan-cadangkan
set -euo pipefail
ENV=/etc/keuangan.env; APP=/opt/keuangan; DIR=/var/backups/keuangan
set -a; . "$ENV"; set +a
mkdir -p "$DIR"; chmod 700 "$DIR"
TS=$(date +%Y%m%d-%H%M)
export MYSQL_PWD="$DB_PASSWORD"
mysqldump -u "$DB_USER" -h "$DB_HOST" --single-transaction --no-tablespaces --routines "$DB_NAME" \
  | gzip > "$DIR/db-$TS.sql.gz"
tar -czf "$DIR/media-$TS.tar.gz" -C "$APP" media
chmod 600 "$DIR"/*-"$TS".*
# simpan 14 hari terakhir
find "$DIR" -type f \( -name 'db-*.sql.gz' -o -name 'media-*.tar.gz' \) -mtime +14 -delete
echo "$(date '+%F %T') cadangan selesai: db-$TS.sql.gz dan media-$TS.tar.gz"
