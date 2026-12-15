#!/usr/bin/env bash
# First install on the server, run once as root:
#   bash /var/www/greatodeal-crm/deploy/setup.sh you@example.com
# The email is your admin login. It makes the database, the .env file (with a new admin password),
# the service and the nginx site. It can be run again safely.
set -euo pipefail
APP=/var/www/greatodeal-crm
PORT=8300
NAME=greatodeal-crm
DB=greatodeal_crm
cd "$APP"

if ! systemctl is-active --quiet $NAME && ss -ltn | grep -q ":$PORT "; then
  echo "Port $PORT is already used by something else. Stop here and tell Claude."; exit 1
fi

python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt

if [ ! -f .env ]; then
  ADMIN="${1:-}"
  if [ -z "$ADMIN" ]; then echo "Give your admin email:  bash deploy/setup.sh you@example.com"; exit 1; fi
  PASS=$(python3 -c "import secrets; print(secrets.token_hex(24))")
  sudo -u postgres psql -v ON_ERROR_STOP=1 -q -c "DO \$\$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '$DB') THEN CREATE ROLE $DB LOGIN; END IF; END \$\$;"
  sudo -u postgres psql -v ON_ERROR_STOP=1 -q -c "ALTER ROLE $DB WITH PASSWORD '$PASS';"
  sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname = '$DB'" | grep -q 1 || sudo -u postgres createdb -O $DB $DB
  cp .env.example .env
  put() { sed -i "s|^$1=.*|$1=$2|" .env; }
  put DATABASE_URL "postgresql://$DB:$PASS@127.0.0.1:5432/$DB"
  put SECRET_KEY "$(python3 -c "import secrets; print(secrets.token_urlsafe(48))")"
  put PUBLIC_BASE_URL "https://crm.greatodeal.tech"
  put ADMIN_EMAIL "$ADMIN"
  put ADMIN_PASSWORD "Crm-$(python3 -c "import secrets; print(secrets.randbelow(900000) + 100000)")"
  put CONTACT_EMAIL "$ADMIN"
  put CHAT_MODEL "claude-haiku-5-5"
  echo "Made .env with a new database password and a new admin login."
fi
chown www-data:www-data .env && chmod 600 .env
mkdir -p data && chown -R www-data:www-data data

.venv/bin/python -m pytest -q -p no:cacheprovider

cp deploy/crm.service /etc/systemd/system/$NAME.service
systemctl daemon-reload
systemctl enable -q $NAME
systemctl restart $NAME

cp deploy/nginx.conf /etc/nginx/sites-available/$NAME.conf
ln -sf /etc/nginx/sites-available/$NAME.conf /etc/nginx/sites-enabled/$NAME.conf
nginx -t && systemctl reload nginx

sleep 3
curl -fsS "http://127.0.0.1:$PORT/health" && echo " - running"
echo "Admin login (keep it private):"
echo "  Address:  https://crm.greatodeal.tech/login"
echo "  Email:    $(grep '^ADMIN_EMAIL=' .env | cut -d= -f2)"
echo "  Password: $(grep '^ADMIN_PASSWORD=' .env | cut -d= -f2)"
