# Clinic voice receptionist

An AI receptionist for a dental clinic. It answers the call, books the visit into a
calendar during the call, and afterwards leaves the front desk a summary with a
hot / follow up / cold mark and the next step.

- `/` is the demo page: one button, talk to the receptionist in the browser.
- `/dashboard` is the front desk view: calls, summaries, lead marks, visits booked.

## How it works

```
caller  <-- voice -->  voice platform (Retell AI)  -- signed HTTPS -->  this app
                                                      /tools/*            calendar (booking.py)
                                                      /webhooks/retell    call summary and lead mark
```

The platform does the listening and speaking. This app holds everything that is
ours: the receptionist's instructions (`app/agent_spec.py`), the calendar
(`app/booking.py`) and the call records. Every request from the platform is checked
against its signature, so nobody else can book or read anything.

## Run it on your computer

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt      (Linux: .venv/bin/pip)
copy .env.example .env                             (Linux: cp)
.venv\Scripts\python -m pytest -q
.venv\Scripts\uvicorn app.main:app --port 8200
```

The page opens without keys, but a call needs the server to be on a public https
address, because the platform calls the tools during the call.

## Put it live (one time)

1. Create an account at retellai.com. New accounts get free credit for test calls.
2. In its dashboard, API Keys: copy the secret key that has the webhook badge.
   Public Keys: add a public key and allow your subdomain (and `localhost`).
3. On the server:
   ```
   git clone <your repo> /var/www/clinic-voice && cd /var/www/clinic-voice
   python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
   cp .env.example .env && nano .env        # keys, PUBLIC_BASE_URL, DASHBOARD_PASSWORD
   mkdir -p data && chown www-data:www-data data
   cp deploy/clinic-voice.service /etc/systemd/system/ && systemctl enable --now clinic-voice
   ```
4. nginx and https: see `deploy/nginx.conf`.
5. Create the receptionist on the platform (also saves her ids into `.env`):
   ```
   .venv/bin/python -m app.setup_agent && systemctl restart clinic-voice
   ```
6. Open the subdomain and press Start the call.

Later updates: `bash deploy/update.sh`. After changing the instructions or the
clinic details, run step 5 again.

## A new clinic

- Clinic name, address, phone, timezone, agent name: `.env`.
- Opening hours and visit length: the top of `app/booking.py`.
- Their own booking system: replace the five functions in `app/booking.py`, keeping
  the same answers. Nothing else changes.
- A real phone number: buy or connect one on the platform and point it at the agent.

## Before real patients

This build is a demo with a made-up clinic. For a real US clinic, sign a BAA with
the voice platform, turn on its HIPAA settings, host this app where patient data is
allowed to live, and replace the SQLite file with the clinic's system.
