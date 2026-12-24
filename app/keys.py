"""Connections the platform admin types into the panel instead of the server's .env file.

Each value is kept encrypted in the settings table and laid over the environment
(config.OVERRIDES), so a saved key works at once and after every restart.
A value from the panel wins over the same name in .env.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config
from .models import Setting
from .security import decrypt, encrypt

# (env name, label, secret, needed)
GROUPS = [
    {"key": "chat", "name": "AI chat",
     "what": "The AI answers website chat, WhatsApp, Messenger and Instagram.",
     "where": "Get the key at console.anthropic.com, under API keys.",
     "fields": [("ANTHROPIC_API_KEY", "API key", True, True)]},
    {"key": "voice", "name": "AI voice calls",
     "what": "The AI answers and makes phone calls.",
     "where": "Get both keys in your Retell dashboard, under API keys. The phone number is only for calls the AI makes itself.",
     "fields": [("RETELL_API_KEY", "API key", True, True), ("RETELL_PUBLIC_KEY", "Public key", True, True),
                ("VOICE_FROM_NUMBER", "Phone number the AI calls from (optional)", False, False)]},
    {"key": "whatsapp", "name": "WhatsApp, Messenger and Instagram",
     "what": "Messages from Meta reach the CRM. Each business then adds its own number in its Settings.",
     "where": "In developers.facebook.com open your app, then App settings, Basic, for the app secret. "
              "The verify word is any word you choose: type the same word in Meta's webhook form.",
     "fields": [("WHATSAPP_APP_SECRET", "App secret", True, True), ("WHATSAPP_VERIFY_TOKEN", "Verify word", True, True)]},
    {"key": "email", "name": "Email sending",
     "what": "Sends pitches to businesses you find, weekly reports and name check results.",
     "where": "Use any mailbox. Ask your email provider for its SMTP server name. Port 465 is the usual one.",
     "fields": [("SMTP_HOST", "SMTP server", False, True), ("SMTP_PORT", "Port", False, False), ("SMTP_USER", "Email address (login)", False, True),
                ("SMTP_PASSWORD", "Password", True, True), ("SMTP_FROM", "Send as (optional)", False, False)]},
    {"key": "pay", "name": "Payment links",
     "what": "The Pay buttons on each business's Plan page.",
     "where": "Paste one payment link per plan from your payment provider. Fill only the plans you sell.",
     "fields": [("PAY_LINK_STARTER", "Starter plan link", False, False), ("PAY_LINK_GROWTH", "Growth plan link", False, False),
                ("PAY_LINK_PRO", "Pro plan link", False, False)]},
    {"key": "paypal", "name": "PayPal (clients pay by themselves)",
     "what": "Clients press Pay on their Plan page and pay with PayPal or a card. The plan starts or renews by itself, no button for you.",
     "where": "In developer.paypal.com open Apps & Credentials, Live, make an app and copy its Client ID and Secret. "
              "Mode: leave empty for real payments, or type sandbox to test.",
     "fields": [("PAYPAL_CLIENT_ID", "Client ID", True, True), ("PAYPAL_SECRET", "Secret", True, True), ("PAYPAL_MODE", "Mode (optional)", False, False)]},
    {"key": "manual_pay", "name": "Payoneer and bank transfer",
     "what": "Shown to clients on their Plan page. They press I paid and type the reference; the plan starts at once and you get one Confirm button.",
     "where": "Type what a client needs to pay you: for Payoneer your Payoneer email or payment request link, for the bank your account name, bank, IBAN and SWIFT.",
     "fields": [("PAYONEER_DETAILS", "Payoneer: email or payment link", False, False), ("BANK_DETAILS", "Bank: name, bank, IBAN, SWIFT", False, False)]},
    {"key": "website", "name": "Greatodeal website",
     "what": "When a business says yes on a call from the website, the website asks this CRM to make its demo and emails the login.",
     "where": "Make up a long password (30 letters and numbers or more). Type the same one on the website: Call agent, Demo CRM.",
     "fields": [("PARTNER_KEY", "Shared key", True, True)]},
]
NAMES = {f[0] for g in GROUPS for f in g["fields"]}


def group(key: str) -> dict | None:
    return next((g for g in GROUPS if g["key"] == key), None)


def load(db: Session) -> None:
    """Lay every saved value over the environment. Run at start and after each change."""
    saved = {}
    for row in db.scalars(select(Setting).where(Setting.key.like("env:%"))):
        name = row.key.removeprefix("env:")
        value = decrypt(row.value) if row.value else ""
        if name in NAMES and value:
            saved[name] = value
    config.OVERRIDES.clear()
    config.OVERRIDES.update(saved)


def save(db: Session, key: str, values: dict[str, str]) -> None:
    """Empty fields are left as they are, so one field can be changed without retyping the rest."""
    for name, _label, _secret, _needed in group(key)["fields"]:
        value = (values.get(name) or "").strip()
        if not value:
            continue
        row = db.get(Setting, f"env:{name}")
        if row:
            row.value = encrypt(value)
        else:
            db.add(Setting(key=f"env:{name}", value=encrypt(value)))
    db.flush()
    load(db)


def clear(db: Session, key: str) -> None:
    for name, *_ in group(key)["fields"]:
        row = db.get(Setting, f"env:{name}")
        if row:
            db.delete(row)
    db.flush()
    load(db)


def listing() -> list[dict]:
    """For the Connections page. Secrets are never sent back, only whether they are set."""
    out = []
    for g in GROUPS:
        fields = []
        for name, label, secret, needed in g["fields"]:
            value = config._get(name)
            fields.append({"name": name, "label": label, "secret": secret, "needed": needed, "set": bool(value),
                           "value": "" if secret else value, "typed_here": name in config.OVERRIDES})
        needed = [f for f in fields if f["needed"]]
        on = all(f["set"] for f in needed) if needed else any(f["set"] for f in fields)
        out.append({"key": g["key"], "name": g["name"], "what": g["what"], "where": g["where"], "on": on,
                    "typed_here": any(f["typed_here"] for f in fields), "fields": fields})
    return out
