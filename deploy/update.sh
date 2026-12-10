#!/usr/bin/env bash
# Update the app on the server:  bash /var/www/greatodeal-crm/deploy/update.sh
# Tests run first; if they fail, the running app is left as it was.
set -euo pipefail
cd /var/www/greatodeal-crm
git pull --ff-only
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt
.venv/bin/python -m pytest -q -p no:cacheprovider
.venv/bin/python -m app.check
mkdir -p data && chown -R www-data:www-data data
systemctl restart greatodeal-crm
sleep 3
curl -fsS http://127.0.0.1:8300/health && echo " - running"
