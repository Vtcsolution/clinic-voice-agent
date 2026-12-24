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

## What runs by itself

| What | How it starts | Where to set it |
| --- | --- | --- |
| A new lead is answered within a minute | Meta lead form, click-to-WhatsApp ad, portal email, website form (`/leads/<key>`), the `/demo` page | Automations 1 |
| Missed call rescue | A caller hangs up early, or does not pick up an AI call | Automations 2 |
| Follow-ups (24 h, 3 days, 7 days) | Every new lead; stops on a reply, a booking or STOP | Automations 3 |
| Review question, 1 to 5 | Two hours after a booking is marked done; 4-5 get the Google link, 1-3 go to the team | Automations 4 |
| Invitation back | The days set on each service or treatment | Automations 5, and the item |
| Payment link and deposits | The AI sends the link; the team marks the deposit paid | Automations 6 |
| Monday report by email | Needs SMTP_* in .env | Automations 7 |
| WhatsApp campaigns | An approved template to a chosen group, 9 AM to 8 PM | Campaigns |
| Portal lead emails | The leads mailbox is read every few minutes | Settings |
| New listing finds its buyers | Adding a property or car | Follow-ups |

WhatsApp rule to remember: a message we start (not a reply within 24 hours) must be an approved
template. Make these in Meta Business with body values `{{1}}` first name, `{{2}}` business name
(the invitation back has three: name, what they came for, business name), and type each template's
name on the Automations page.

## Your own ads

Send ads to `PUBLIC_BASE_URL/demo` (add `?utm_campaign=...` and `?lang=ar` for Arabic). The visitor
gets a demo with their business name in a minute, and becomes a lead in your own workspace (the
company named after BRAND, niche "Other services"), with the ad that brought them. Connect your own
WhatsApp, Facebook page and templates in that workspace so they are answered at once too.

## From demo to client, without setting anything up by hand

1. A prospect gets a demo. On its Plan page they press **Choose this plan** (prices: set-up once + monthly, USD).
2. You see it on **Clients** (platform menu), Demos tab. After they pay, press **Start plan**: the demo becomes their
   workspace, the sample data goes, their services and settings stay, and the owner gets a welcome email.
3. The client opens **Connect** and links their leads themselves: one code for any website (WordPress plugin download,
   Shopify, Wix, Squarespace, Webflow, Tag Manager or any site), which adds the AI chat and sends every contact form
   in as a lead; WhatsApp and Facebook with two fields each; Zapier or a developer through the lead address.
4. **Clients** shows every client's package, days left, call minutes and AI replies used, and what is connected,
   never their customers or messages. **Renew** adds a month and thanks them. Reminders go by email 7, 3 and 1 days
   before the paid-until day, on the day and after it, and a band on their dashboard says it.
5. **Updates to clients** sends news or a new feature to all clients or only some plans (shown in their dashboard,
   emailed if ticked).
6. Each business can change its colours, sidebar, icons, font, logo and menu names on **Appearance**.

## Plans

Demo and trial are capped (call minutes and AI replies), so a shared link cannot run up costs.
After a customer pays, set the plan and the paid-until day in Companies, Plan. When that day passes
the AI agents pause until it is renewed.

## After changing the agents' tools

Run "Set up voice agents" again on the Connections page: it sends the new tools (payment link,
rental dates) to the voice platform.

## Find businesses

Platform admin, Find businesses: pick a kind of business and an area, choose a source, press Find.

| Source | Key | Gives |
| --- | --- | --- |
| OpenStreetMap | none | Name, often phone and website. Its free servers are sometimes busy: try again or use another source |
| TomTom | free, developer.tomtom.com | Name, phone, website, address |
| Geoapify | free, geoapify.com | Name, phone, email, website, address |
| Google Maps | console.cloud.google.com, Places API (New), needs a card | The most businesses, with rating and review count |

Keys are typed under "Map keys" on that page (kept encrypted, never shown again) or set in .env.
"All sources" asks every source that has a key and keeps each business once. Then: Read websites
(email, WhatsApp, has chat or booking), Make demo (their own demo, filled from their website), and
Pitch (one-tap WhatsApp by hand, or one email each). A skipped business never comes back.

## Trademark and legal services (free brand name check)

A company of this kind gets a public page, `/check/<its-slug>`: a visitor types a brand name and
sees high risk, needs a closer look, or no direct match, with the live marks that are the same or
close. The visitor becomes a lead with the brand and the result on them, gets the result by email
(needs SMTP_*), and the AI agent page is the next step to book a consultation.

The check asks a trademark records service (markerapi.com: US records, a free account covers
1,000 checks a month). Type the account on Connections, "Trademark records account", or set
MARKER_API_USERNAME and MARKER_API_PASSWORD. Without an account the visitor is told the result
will be sent, and the team gets a follow-up to check by hand. It is a first look, never a legal
opinion, and it does not cover similar-sounding names or Canadian records.

## Easy to operate

- **Start here** (platform admin): numbered steps from first key to first pitch. Each step has one button and ticks itself when done.
- **Connections**: every key is typed into the panel (Add, paste, Save). It is kept encrypted in the database and works at once; nothing to edit on the server. A value typed here wins over the same name in `.env`.
- **Get set up** (each business, on Overview): what is left to do, with a button for each.
- The menu shows the everyday pages; Grow and Account fold away.
