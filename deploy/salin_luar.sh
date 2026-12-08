#!/usr/bin/env bash
# Menyalin cadangan terbaru ke TEMPAT LAIN di luar server ini (supaya aman bila VPS rusak/hilang).
#   keuangan-salin-luar            -> salin cadangan terbaru (otomatis tiap hari 03:00)
#   keuangan-salin-luar buka BERKAS.enc [KELUARAN]   -> membuka berkas cadangan yang terenkripsi
# Pengaturan ada di /etc/keuangan-luar.conf (dibuat oleh pasang_cadangan_luar.sh).
set -euo pipefail
CONF="${KEUANGAN_LUAR_CONF:-/etc/keuangan-luar.conf}"
DIR="${KEUANGAN_CADANGAN_DIR:-/var/backups/keuangan}"
STATUS="${KEUANGAN_LUAR_STATUS:-/var/log/keuangan-luar.status}"
[ -f "$CONF" ] || { echo "Pengaturan $CONF belum ada. Jalankan dulu: sudo bash deploy/pasang_cadangan_luar.sh"; exit 1; }
# shellcheck disable=SC1090
. "$CONF"
METODE="${METODE:-}"; TUJUAN="${TUJUAN:-}"; SANDI_FILE="${SANDI_FILE:-}"; SIMPAN_HARI="${SIMPAN_HARI:-30}"

if [ "${1:-}" = "buka" ]; then
  [ -n "${2:-}" ] || { echo "Cara pakai: keuangan-salin-luar buka <berkas.enc> [berkas-keluaran]"; exit 1; }
  [ -n "$SANDI_FILE" ] && [ -f "$SANDI_FILE" ] || { echo "Berkas kunci ($SANDI_FILE) tidak ditemukan. Salin kunci Anda ke path itu dulu."; exit 1; }
  IN="$2"; OUT="${3:-${IN%.enc}}"
  openssl enc -d -aes-256-cbc -pbkdf2 -pass "file:$SANDI_FILE" -in "$IN" -out "$OUT"
  echo "Terbuka: $OUT"
  exit 0
fi

gagal() { echo "$(date '+%F %T') GAGAL: $*" | tee -a "$STATUS" >&2; exit 1; }
[ -n "$METODE" ] && [ -n "$TUJUAN" ] || gagal "METODE/TUJUAN belum diisi di $CONF"

DB=$(ls -1t "$DIR"/db-*.sql.gz 2>/dev/null | head -n1 || true)
MEDIA=$(ls -1t "$DIR"/media-*.tar.gz 2>/dev/null | head -n1 || true)
[ -n "$DB" ] && [ -n "$MEDIA" ] || gagal "tidak ada cadangan di $DIR (jalankan: sudo keuangan-cadangkan)"

STG=$(mktemp -d "${TMPDIR:-/var/tmp}/keuangan-luar.XXXXXX")
trap 'rm -rf "$STG"' EXIT
chmod 700 "$STG"
for f in "$DB" "$MEDIA"; do
  if [ -n "$SANDI_FILE" ]; then
    [ -f "$SANDI_FILE" ] || gagal "berkas kunci $SANDI_FILE tidak ada"
    openssl enc -aes-256-cbc -pbkdf2 -salt -pass "file:$SANDI_FILE" -in "$f" -out "$STG/$(basename "$f").enc" \
      || gagal "enkripsi $f"
  else
    cp "$f" "$STG/"
  fi
done

case "$METODE" in
  rclone)
    rclone copy "$STG" "$TUJUAN" || gagal "rclone copy ke $TUJUAN"
    rclone delete "$TUJUAN" --min-age "${SIMPAN_HARI}d" || gagal "rclone delete (pembersihan lama)"
    ;;
  rsync)
    # TUJUAN berbentuk user@host:/folder/tujuan
    HOST="${TUJUAN%%:*}"; PATHJAUH="${TUJUAN#*:}"
    rsync -a -e "ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new" "$STG"/ "$TUJUAN"/ || gagal "rsync ke $TUJUAN"
    ssh -o BatchMode=yes "$HOST" "find '$PATHJAUH' -type f -mtime +$SIMPAN_HARI -delete" || gagal "pembersihan di $HOST"
    ;;
  folder)
    # TUJUAN berupa folder di server ini (mis. disk tambahan atau folder yang di-mount)
    mkdir -p "$TUJUAN" || gagal "tidak bisa membuat $TUJUAN"
    cp "$STG"/* "$TUJUAN"/ || gagal "salin ke $TUJUAN"
    find "$TUJUAN" -type f -mtime +"$SIMPAN_HARI" -delete
    ;;
  *) gagal "METODE '$METODE' tidak dikenal (pilih: rclone, rsync, folder)";;
esac

echo "$(date '+%F %T') OK: $(basename "$DB"), $(basename "$MEDIA") -> $METODE:$TUJUAN" | tee -a "$STATUS"
