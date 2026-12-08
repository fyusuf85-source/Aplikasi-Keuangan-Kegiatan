#!/usr/bin/env bash
# Memasang halaman portal (statis) pada nginx dengan domain sendiri + HTTPS.
#   sudo bash deploy/pasang_portal.sh
# Aman diulang: dipakai juga untuk memperbarui isi portal setelah aplikasi.js diubah.
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Jalankan dengan sudo."; exit 1; }
SUMBER="$(cd "$(dirname "$0")/.." && pwd)/portal"
WEB=/var/www/portal
CONF=/etc/keuangan-portal.conf
[ -f "$SUMBER/index.html" ] || { echo "Folder portal tidak ditemukan di $SUMBER"; exit 1; }

if [ -f "$CONF" ]; then
  # shellcheck disable=SC1090
  . "$CONF"
  echo "Memakai pengaturan lama: domain $DOMAIN"
else
  read -rp "Nama domain portal (mis. portal.pis.sch.id): " DOMAIN
  DOMAIN="${DOMAIN// /}"
  [ -n "$DOMAIN" ] || { echo "Domain wajib diisi."; exit 1; }
  read -rp "Email untuk sertifikat HTTPS: " EMAIL
  printf 'DOMAIN=%s\nEMAIL=%s\n' "$DOMAIN" "$EMAIL" > "$CONF"
  chmod 600 "$CONF"
fi

export DEBIAN_FRONTEND=noninteractive
apt-get install -y nginx certbot python3-certbot-nginx rsync >/dev/null
mkdir -p "$WEB"
rsync -a --delete --exclude 'BACA-SAYA.txt' "$SUMBER"/ "$WEB"/
chown -R www-data:www-data "$WEB"
find "$WEB" -type d -exec chmod 755 {} \; ; find "$WEB" -type f -exec chmod 644 {} \;

if [ ! -f /etc/nginx/sites-available/portal ]; then
cat > /etc/nginx/sites-available/portal <<EOT
server {
    listen 80;
    server_name ${DOMAIN};
    root ${WEB};
    index index.html;
    add_header X-Content-Type-Options nosniff always;
    add_header X-Frame-Options DENY always;
    add_header Referrer-Policy strict-origin-when-cross-origin always;
    location / { try_files \$uri \$uri/ =404; }
    location ~* \.(js|png|jpg|css)\$ { expires 5m; }
}
EOT
ln -sf /etc/nginx/sites-available/portal /etc/nginx/sites-enabled/portal
nginx -t
systemctl reload nginx
if [ -n "${EMAIL:-}" ]; then
  certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos -m "$EMAIL" --redirect \
    || echo "!! Sertifikat HTTPS gagal. Pastikan ${DOMAIN} sudah mengarah ke IP server ini, lalu jalankan: certbot --nginx -d ${DOMAIN}"
fi
fi
echo "Portal terpasang: https://${DOMAIN}"
