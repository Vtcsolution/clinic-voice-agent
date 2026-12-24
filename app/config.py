"""Platform settings, read from the environment (and from .env when it is there).

Everything that belongs to one business (name, hours, agent name, WhatsApp number)
lives in the database on its Company row, not here.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


# Values the platform admin typed into the panel (see keys.py). They win over .env.
OVERRIDES: dict[str, str] = {}


def _get(name: str, default: str = "") -> str:
    return (OVERRIDES.get(name) or os.environ.get(name) or default).strip()


@dataclass(frozen=True)
class Settings:
    database_url: str
    secret_key: str
    public_base_url: str
    brand: str
    admin_email: str
    admin_password: str
    contact_email: str
    contact_whatsapp: str
    # voice platform
    retell_api_key: str
    retell_public_key: str
    retell_model: str
    voice_languages: list[str]
    voice_from_number: str
    # chat agent
    anthropic_api_key: str
    chat_model: str
    # WhatsApp (one Meta app for the platform; each business adds its own number)
    wa_app_secret: str
    wa_verify_token: str
    wa_api_version: str
    # jobs
    jobs_on: bool
    geo_on: bool          # look up the country and city of a demo visitor (their address goes to a lookup service)
    # email (weekly reports): any SMTP account
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_password: str
    smtp_from: str
    # pay links shown on the Plan page, one per plan
    pay_links: dict
    # clients pay by themselves (billing.py): PayPal is checked by itself; Payoneer and bank details are shown to the client
    paypal_client_id: str
    paypal_secret: str
    paypal_mode: str
    payoneer_details: str
    bank_details: str
    meta_pixel_id: str
    # the Greatodeal website asks for demos with this shared key (routes/partner.py)
    partner_key: str


def settings() -> Settings:
    """Read fresh each time, so tests and the setup script see changes."""
    return Settings(
        database_url=_get("DATABASE_URL", f"sqlite:///{(ROOT / 'data' / 'crm.db').as_posix()}"),
        secret_key=_get("SECRET_KEY"),
        public_base_url=_get("PUBLIC_BASE_URL").rstrip("/"),
        brand=_get("BRAND", "Greatodeal"),
        admin_email=_get("ADMIN_EMAIL").lower(),
        admin_password=_get("ADMIN_PASSWORD"),
        contact_email=_get("CONTACT_EMAIL"),
        contact_whatsapp="".join(ch for ch in (_get("CONTACT_WHATSAPP") or "923011060841") if ch.isdigit()),
        retell_api_key=_get("RETELL_API_KEY"),
        retell_public_key=_get("RETELL_PUBLIC_KEY"),
        retell_model=_get("RETELL_MODEL", "gpt-4.1"),
        voice_languages=[x.strip() for x in _get("VOICE_LANGUAGES", "en-US").split(",") if x.strip()],
        voice_from_number=_get("VOICE_FROM_NUMBER"),
        anthropic_api_key=_get("ANTHROPIC_API_KEY"),
        chat_model=_get("CHAT_MODEL", "claude-haiku-5-5"),
        wa_app_secret=_get("WHATSAPP_APP_SECRET"),
        wa_verify_token=_get("WHATSAPP_VERIFY_TOKEN"),
        wa_api_version=_get("WHATSAPP_API_VERSION", "v23.0"),
        jobs_on=_get("JOBS_ON", "1") == "1",
        geo_on=_get("GEO_ON", "1") == "1",
        smtp_host=_get("SMTP_HOST"),
        smtp_port=int(_get("SMTP_PORT", "465") or 465),
        smtp_user=_get("SMTP_USER"),
        smtp_password=_get("SMTP_PASSWORD"),
        smtp_from=_get("SMTP_FROM") or _get("SMTP_USER"),
        pay_links={k: _get(f"PAY_LINK_{k.upper()}") for k in ("starter", "growth", "pro")},
        paypal_client_id=_get("PAYPAL_CLIENT_ID"),
        paypal_secret=_get("PAYPAL_SECRET"),
        paypal_mode="sandbox" if _get("PAYPAL_MODE").lower() == "sandbox" else "live",
        payoneer_details=_get("PAYONEER_DETAILS"),
        bank_details=_get("BANK_DETAILS"),
        meta_pixel_id=_get("META_PIXEL_ID"),
        partner_key=_get("PARTNER_KEY"),
    )
