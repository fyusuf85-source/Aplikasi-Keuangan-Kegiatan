#!/usr/bin/env bash
# Memasang versi baru aplikasi (data tetap). Jalankan dari folder hasil ekstrak ZIP baru:
#   sudo bash deploy/perbarui.sh
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Jalankan dengan sudo."; exit 1; }
SUMBER="$(cd "$(dirname "$0")/.." && pwd)"
APP=/opt/keuangan; ENV=/etc/keuangan.env
[ -f "$ENV" ] || { echo "Belum ada pemasangan. Jalankan pasang_server.sh dahulu."; exit 1; }

echo "== Cadangan sebelum pembaruan =="
/usr/local/bin/keuangan-cadangkan
systemctl stop keuangan
rsync -a --delete \
  --exclude 'venv' --exclude 'media' --exclude 'db.sqlite3' --exclude '__pycache__' \
  --exclude 'core/migrations/0*.py' --exclude '.git' \
  "$SUMBER"/ "$APP"/
"$APP/venv/bin/pip" install -r "$APP/requirements-server.txt" -q
chown -R keuangan:keuangan "$APP"
jalankan() {
  sudo -u keuangan bash -c 'set -a; . "$0"; set +a; cd "$1"; shift; exec venv/bin/python manage.py "$@"' "$ENV" "$APP" "$@"
}
jalankan makemigrations core
jalankan migrate
jalankan siapkan_data
install -m 755 "$APP/deploy/cadangkan.sh" /usr/local/bin/keuangan-cadangkan
install -m 755 "$APP/deploy/pulihkan.sh" /usr/local/bin/keuangan-pulihkan
# pengingat harian (dipasang juga pada server lama yang dipasang sebelum fitur ini ada)
cat > /usr/local/bin/keuangan-pengingat <<PENGINGAT
#!/bin/bash
set -a; . "$ENV"; set +a
cd "$APP" && exec sudo -E -u keuangan venv/bin/python manage.py kirim_pengingat
PENGINGAT
chmod 755 /usr/local/bin/keuangan-pengingat
echo "0 7 * * * root /usr/local/bin/keuangan-pengingat >> /var/log/keuangan-pengingat.log 2>&1" > /etc/cron.d/keuangan-pengingat
chmod 644 /etc/cron.d/keuangan-pengingat
# salinan cadangan ke luar server: perbarui skripnya bila sudah pernah dipasang
[ -f /etc/keuangan-luar.conf ] && install -m 755 "$APP/deploy/salin_luar.sh" /usr/local/bin/keuangan-salin-luar || true
systemctl start keuangan
echo "Pembaruan selesai."
