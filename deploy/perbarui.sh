#!/usr/bin/env bash
# Memasang versi baru aplikasi (data tetap). Jalankan dari folder hasil ekstrak ZIP baru:
#   sudo bash deploy/perbarui.sh
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Jalankan dengan sudo."; exit 1; }
SUMBER="$(cd "$(dirname "$0")/.." && pwd)"
APP=/opt/keuangan; ENV=/etc/keuangan.env
[ -f "$ENV" ] || { echo "Belum ada pemasangan. Jalankan pasang_server.sh dahulu."; exit 1; }

RELEASE="$APP/.release-$(date +%Y%m%d-%H%M%S)"
ROLLBACK="$APP/.rollback"
HEALTH_URL="${KEUANGAN_HEALTH_URL:-http://127.0.0.1:8001/masuk/}"

rollback() {
  echo "!! Pembaruan gagal. Mengembalikan versi sebelumnya..."
  systemctl stop keuangan || true
  if [ -d "$ROLLBACK" ]; then
    rsync -a --delete \
      --exclude 'venv' --exclude 'media' --exclude 'db.sqlite3' --exclude '__pycache__' \
      "$ROLLBACK"/ "$APP"/
    chown -R keuangan:keuangan "$APP"
    systemctl start keuangan || true
  fi
}
trap rollback ERR

echo "== Cadangan sebelum pembaruan =="
/usr/local/bin/keuangan-cadangkan
systemctl stop keuangan
mkdir -p "$RELEASE"
rsync -a --delete \
  --exclude 'venv' --exclude 'media' --exclude 'db.sqlite3' --exclude '__pycache__' \
  --exclude '.git' --exclude '.release-*' --exclude '.rollback' \
  "$SUMBER"/ "$RELEASE"/
if [ -d "$APP" ]; then
  mkdir -p "$ROLLBACK"
  rsync -a --delete \
    --exclude 'venv' --exclude 'media' --exclude 'db.sqlite3' --exclude '__pycache__' \
    --exclude '.release-*' --exclude '.rollback' \
    "$APP"/ "$ROLLBACK"/
fi
rsync -a --delete \
  --exclude 'venv' --exclude 'media' --exclude 'db.sqlite3' --exclude '__pycache__' \
  --exclude '.git' --exclude '.release-*' --exclude '.rollback' \
  "$RELEASE"/ "$APP"/
"$APP/venv/bin/pip" install -r "$APP/requirements-lock.txt" -q
chown -R keuangan:keuangan "$APP"
jalankan() {
  sudo -u keuangan bash -c 'set -a; . "$0"; set +a; cd "$1"; shift; exec venv/bin/python manage.py "$@"' "$ENV" "$APP" "$@"
}
if ! jalankan makemigrations --check --dry-run; then
  echo "!! Ada perubahan model tanpa migration. Buat/review migration di development terlebih dahulu."
  exit 1
fi
jalankan migrate --noinput
jalankan collectstatic --noinput
jalankan siapkan_data
install -m 755 "$APP/deploy/cadangkan.sh" /usr/local/bin/keuangan-cadangkan
install -m 755 "$APP/deploy/pulihkan.sh" /usr/local/bin/keuangan-pulihkan
cat > /usr/local/bin/keuangan-pengingat <<PENGINGAT
#!/bin/bash
set -a; . "$ENV"; set +a
cd "$APP" && exec sudo -E -u keuangan venv/bin/python manage.py kirim_pengingat
PENGINGAT
chmod 755 /usr/local/bin/keuangan-pengingat
echo "0 7 * * * root /usr/local/bin/keuangan-pengingat >> /var/log/keuangan-pengingat.log 2>&1" > /etc/cron.d/keuangan-pengingat
chmod 644 /etc/cron.d/keuangan-pengingat
[ -f /etc/keuangan-luar.conf ] && install -m 755 "$APP/deploy/salin_luar.sh" /usr/local/bin/keuangan-salin-luar || true
systemctl start keuangan
sleep 2
curl --fail --silent --show-error --max-time 15 "$HEALTH_URL" >/dev/null
rm -rf "$ROLLBACK"
rm -rf "$RELEASE"
trap - ERR
echo "Pembaruan selesai dan health check berhasil: $HEALTH_URL"
