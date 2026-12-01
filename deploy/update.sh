#!/usr/bin/env bash
# Update the app on the server:  bash /var/www/clinic-voice/deploy/update.sh
set -euo pipefail
cd /var/www/clinic-voice
git pull --ff-only
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt
.venv/bin/python -m pytest -q
mkdir -p data && chown -R www-data:www-data data
systemctl restart clinic-voice
sleep 2
curl -fsS http://127.0.0.1:8200/health && echo " - running"
