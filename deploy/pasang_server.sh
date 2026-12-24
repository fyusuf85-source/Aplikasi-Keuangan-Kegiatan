#!/usr/bin/env bash
# Pemasangan Aplikasi Keuangan Kegiatan di VPS Ubuntu 24.04 + MySQL.
# Jalankan:  sudo bash deploy/pasang_server.sh   (dari dalam folder hasil ekstrak ZIP)
set -euo pipefail

[ "$(id -u)" -eq 0 ] || { echo "Jalankan dengan sudo."; exit 1; }
SUMBER="$(cd "$(dirname "$0")/.." && pwd)"
APP=/opt/keuangan
ENV=/etc/keuangan.env
[ -f "$SUMBER/manage.py" ] || { echo "manage.py tidak ditemukan. Jalankan dari folder aplikasi."; exit 1; }

echo "=== 1/9 Pertanyaan awal ==="
if [ -f "$ENV" ]; then
  echo "Pemasangan sebelumnya terdeteksi ($ENV). Memakai pengaturan lama. Untuk pembaruan gunakan perbarui.sh."
  DOMAIN=$(grep '^DJANGO_DOMAIN=' "$ENV" | cut -d= -f2- || true)
else
  read -rp "Nama domain (mis. keuangan.contoh.sch.id), kosongkan bila belum ada: " DOMAIN
  DOMAIN="${DOMAIN// /}"
  EMAIL=""
  if [ -n "$DOMAIN" ]; then
    read -rp "Email untuk sertifikat HTTPS (pemberitahuan masa berlaku): " EMAIL
  fi
fi
IP=$(hostname -I | awk '{print $1}')

echo "=== 2/9 Memasang paket sistem ==="
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y python3 python3-venv python3-dev build-essential pkg-config \
  default-libmysqlclient-dev nginx rsync openssl curl cron certbot python3-certbot-nginx
systemctl enable --now mysql
systemctl enable --now cron

echo "=== 3/9 Menyiapkan pengguna dan folder ==="
id keuangan >/dev/null 2>&1 || useradd --system --home "$APP" --shell /usr/sbin/nologin keuangan
mkdir -p "$APP" /var/backups/keuangan
rsync -a --delete \
  --exclude 'venv' --exclude 'media' --exclude 'db.sqlite3' --exclude '__pycache__' \
  --exclude 'core/migrations/0*.py' --exclude '.git' \
  "$SUMBER"/ "$APP"/
mkdir -p "$APP/media"

echo "=== 4/9 Menyiapkan database MySQL ==="
if [ ! -f "$ENV" ]; then
  DBPASS=$(openssl rand -hex 16)
  SECRET=$(python3 -c "import secrets;print(secrets.token_urlsafe(60))")
  mysql <<SQL
CREATE DATABASE IF NOT EXISTS keuangan_kegiatan CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'keuangan'@'localhost' IDENTIFIED BY '${DBPASS}';
ALTER USER 'keuangan'@'localhost' IDENTIFIED BY '${DBPASS}';
GRANT ALL PRIVILEGES ON keuangan_kegiatan.* TO 'keuangan'@'localhost';
FLUSH PRIVILEGES;
SQL
  HOSTS="127.0.0.1,localhost,${IP}"
  if [ -n "$DOMAIN" ]; then
    HOSTS="${DOMAIN},${HOSTS}"; ORIGIN="https://${DOMAIN}"; SSL=1
  else
    ORIGIN="http://${IP}"; SSL=0
  fi
  cat > "$ENV" <<EOT
DJANGO_SECRET_KEY=${SECRET}
DJANGO_DEBUG=0
DJANGO_ALLOWED_HOSTS=${HOSTS}
DJANGO_CSRF_ORIGINS=${ORIGIN}
DJANGO_SSL_REDIRECT=${SSL}
DJANGO_DOMAIN=${DOMAIN}
DB_ENGINE=mysql
DB_NAME=keuangan_kegiatan
DB_USER=keuangan
DB_PASSWORD=${DBPASS}
DB_HOST=127.0.0.1
DB_PORT=3306
EOT
  chown root:keuangan "$ENV"; chmod 640 "$ENV"
fi

echo "=== 5/9 Memasang Python dan pustaka ==="
python3 -m venv "$APP/venv"
"$APP/venv/bin/pip" install --upgrade pip -q
"$APP/venv/bin/pip" install -r "$APP/requirements-server.txt" -q
chown -R keuangan:keuangan "$APP"

jalankan() {
  sudo -u keuangan bash -c 'set -a; . "$0"; set +a; cd "$1"; shift; exec venv/bin/python manage.py "$@"' "$ENV" "$APP" "$@"
}

echo "=== 6/9 Menyiapkan tabel dan data awal ==="
jalankan makemigrations core
jalankan migrate
jalankan collectstatic --noinput
jalankan siapkan_data
if ! jalankan shell -c "from core.models import Pengguna;import sys;sys.exit(0 if Pengguna.objects.exists() else 1)"; then
  echo ">> Buat akun Administrator pertama (ketik nama pengguna dan kata sandi yang kuat):"
  jalankan createsuperuser
fi

echo "=== 7/9 Menjalankan aplikasi sebagai layanan ==="
cat > /etc/systemd/system/keuangan.service <<EOT
[Unit]
Description=Aplikasi Keuangan Kegiatan
After=network.target mysql.service

[Service]
User=keuangan
Group=keuangan
WorkingDirectory=${APP}
EnvironmentFile=${ENV}
ExecStart=${APP}/venv/bin/gunicorn config.wsgi:application --bind 127.0.0.1:8001 --workers 3 --timeout 60
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOT
systemctl daemon-reload
systemctl enable --now keuangan
systemctl restart keuangan

echo "=== 8/9 Menyiapkan nginx ==="
NAMA="${DOMAIN:-_}"
cat > /etc/nginx/sites-available/keuangan <<EOT
server {
    listen 80;
    server_name ${NAMA};
    client_max_body_size 20M;
    location /static/ {
        alias ${APP}/staticfiles/;
    }
    location / {
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_read_timeout 60s;
    }
}
EOT
ln -sf /etc/nginx/sites-available/keuangan /etc/nginx/sites-enabled/keuangan
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl reload nginx
if [ -n "$DOMAIN" ] && [ -n "${EMAIL:-}" ]; then
  certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos -m "$EMAIL" --redirect \
    || echo "!! Sertifikat HTTPS gagal. Pastikan domain sudah mengarah ke ${IP}, lalu jalankan: certbot --nginx -d ${DOMAIN}"
fi

echo "=== 9/9 Pencadangan harian otomatis ==="
install -m 755 "$APP/deploy/cadangkan.sh" /usr/local/bin/keuangan-cadangkan
install -m 755 "$APP/deploy/pulihkan.sh" /usr/local/bin/keuangan-pulihkan
echo "15 2 * * * root /usr/local/bin/keuangan-cadangkan >> /var/log/keuangan-cadangan.log 2>&1" > /etc/cron.d/keuangan-cadangan
chmod 644 /etc/cron.d/keuangan-cadangan
cat > /usr/local/bin/keuangan-pengingat <<PENGINGAT
#!/bin/bash
set -a; . "$ENV"; set +a
cd "$APP" && exec sudo -E -u keuangan venv/bin/python manage.py kirim_pengingat
PENGINGAT
chmod 755 /usr/local/bin/keuangan-pengingat
echo "0 7 * * * root /usr/local/bin/keuangan-pengingat >> /var/log/keuangan-pengingat.log 2>&1" > /etc/cron.d/keuangan-pengingat
chmod 644 /etc/cron.d/keuangan-pengingat

echo
echo "============================================================"
if [ -n "$DOMAIN" ]; then echo " Selesai. Buka:  https://${DOMAIN}"; else echo " Selesai. Buka:  http://${IP}   (belum HTTPS: belum ada domain)"; fi
echo " Cadangan harian pukul 02:15 di /var/backups/keuangan"
echo "============================================================"
