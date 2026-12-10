# Greatodeal CRM and AI agents

A CRM for UAE businesses with three AI agents that share one brain and one set of tools:

- **AI call agent**: answers calls in the browser or on a phone number, calls new leads back, books into the calendar.
- **AI chat agent**: answers the website chat bubble and WhatsApp, with the same tools.
- **CRM**: contacts, pipeline, inbox, calls, calendar, follow-ups, catalogue, reminders, team, settings.

Four niches, each with its own words, pipeline, fields, hours, agent job and demo data (`app/niches.py`):
real estate, clinics and doctors, beauty salons and spas, car rental and dealers.

Many companies on one PostgreSQL database. Every row carries `company_id`; one company never sees another.

## Pages

| Address | Who | What |
|---|---|---|
| `/` | anyone | the landing page |
| `/c/<slug>` | anyone | a business's AI page: talk to its call agent, chat with its chat agent |
| `/widget.js` | the business's website | the chat bubble: `<script src=".../widget.js" data-key="..." async></script>` |
| `/login`, `/app` | the business and its team | the dashboard |
| `/go/<token>` | a prospect or new team member | a one-click link that signs them in |
| `/app#admin` | the platform admin | all companies, make a demo, connections |

## How it works

```
caller  <-- voice -->  voice platform (Retell)  -- signed -->  /voice/tools/*   (search, book, move, cancel, save lead, call back)
                                                             /voice/webhook   (summary, lead mark, next step -> CRM)
WhatsApp  -- Meta Cloud API, signed -->  /whatsapp/webhook  -> chat agent -> reply on WhatsApp
website chat bubble  -->  /chat/<key>/*  -> chat agent
```

- `app/tools.py`: what the agents can do. `app/schedule.py`: the calendar. `app/crm.py`: contacts and timeline.
- `app/voice.py`: one shared voice agent per niche; each call gets the company's facts as dynamic variables.
- `app/chat.py`: the chat agent (Claude) with the same tools. A person can take over any chat.
- `app/jobs.py`: WhatsApp reminders the day before a booking (needs an approved template with 5 values: name, what, day, time, business).

## On a laptop

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env        (set SECRET_KEY, ADMIN_EMAIL, ADMIN_PASSWORD; DATABASE_URL empty = SQLite)
.venv\Scripts\python -m pytest -q
.venv\Scripts\uvicorn app.main:app --port 8300
```

## On the VPS (one time)

```
# database
sudo -u postgres psql -c "CREATE USER greatodeal_crm WITH PASSWORD 'a-long-password';"
sudo -u postgres psql -c "CREATE DATABASE greatodeal_crm OWNER greatodeal_crm;"

# app
git clone <repo> /var/www/greatodeal-crm && cd /var/www/greatodeal-crm && git checkout crm
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env && nano .env
mkdir -p data && chown -R www-data:www-data data && chown www-data:www-data .env && chmod 600 .env
cp deploy/crm.service /etc/systemd/system/greatodeal-crm.service && systemctl enable --now greatodeal-crm
cp deploy/nginx.conf /etc/nginx/sites-available/greatodeal-crm.conf
ln -s /etc/nginx/sites-available/greatodeal-crm.conf /etc/nginx/sites-enabled/ && nginx -t && systemctl reload nginx
certbot --nginx -d crm.greatodeal.tech
.venv/bin/python -m app.check
```

Then sign in at `/login` with ADMIN_EMAIL, open **Connections**, and press **Set up voice agents** (needs RETELL_API_KEY and PUBLIC_BASE_URL).

Later updates: `bash /var/www/greatodeal-crm/deploy/update.sh` (tests first; the running app is kept if they fail).

## WhatsApp

1. developers.facebook.com: one app with the WhatsApp product. Put its App secret in `WHATSAPP_APP_SECRET`.
2. Webhook: callback `https://crm.greatodeal.tech/whatsapp/webhook`, verify token = `WHATSAPP_VERIFY_TOKEN`, subscribe to `messages`.
3. Each business: in its Settings, the phone number ID and a permanent access token of its own WhatsApp Business number.

## UAE notes

- AI calls to leads go out 9 AM to 6 PM business time only, and never to contacts marked Do not call.
- Clinics: the agents never give medical advice and send emergencies to 998. For real patient data, check where data may be hosted and sign the voice platform's data agreement first.
