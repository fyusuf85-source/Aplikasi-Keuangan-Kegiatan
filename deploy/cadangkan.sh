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
[ -s "$DIR/db-$TS.sql.gz" ] || { echo "Cadangan database kosong." >&2; exit 1; }
[ -s "$DIR/media-$TS.tar.gz" ] || { echo "Cadangan media kosong." >&2; exit 1; }
gzip -t "$DIR/db-$TS.sql.gz"
tar -tzf "$DIR/media-$TS.tar.gz" >/dev/null
(
  cd "$DIR"
  sha256sum "db-$TS.sql.gz" "media-$TS.tar.gz" > "sha256-$TS.txt"
)
chmod 600 "$DIR"/*-"$TS".*
# simpan 14 hari terakhir

find "$DIR" -type f \( -name 'db-*.sql.gz' -o -name 'media-*.tar.gz' -o -name 'sha256-*.txt' \) -mtime +14 -delete
echo "$(date '+%F %T') cadangan selesai: db-$TS.sql.gz dan media-$TS.tar.gz"
