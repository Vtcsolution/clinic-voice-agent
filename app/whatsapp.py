"""WhatsApp: one Meta app for the platform; each business connects its own number
(phone number id + access token, kept encrypted). Incoming messages go to the chat
agent; replies, staff messages and reminders go out through the Cloud API.
"""

import hashlib
import hmac
import logging
from datetime import datetime, timedelta, timezone

import httpx

from .config import settings
from .models import Company, Conversation
from .security import aware, decrypt

log = logging.getLogger("whatsapp")
WINDOW = timedelta(hours=24)   # free-form messages only within 24 hours of the customer's last message


def signature_ok(raw: bytes, header: str | None) -> bool:
    secret = settings().wa_app_secret
    if not secret or not header or not header.startswith("sha256="):
        return False
    want = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(want, header.removeprefix("sha256="))


def incoming(payload: dict) -> list[dict]:
    """[{phone_number_id, from, name, id, text, kind}] from a webhook body. Status updates are skipped."""
    out = []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            v = change.get("value") or {}
            pid = str((v.get("metadata") or {}).get("phone_number_id") or "")
            names = {str(c.get("wa_id") or c.get("user_id") or ""): ((c.get("profile") or {}).get("name") or "") for c in v.get("contacts") or []}
            for m in v.get("messages") or []:
                sender = str(m.get("from") or m.get("from_user_id") or "")
                kind = m.get("type") or ""
                if kind == "text":
                    text = (m.get("text") or {}).get("body") or ""
                elif kind == "button":
                    text = (m.get("button") or {}).get("text") or ""
                elif kind == "interactive":
                    i = m.get("interactive") or {}
                    text = ((i.get("button_reply") or i.get("list_reply") or {}).get("title")) or ""
                else:
                    text = f"[{kind or 'message'}]"
                ref = m.get("referral") or {}   # they came from a click-to-WhatsApp ad
                if pid and sender:
                    out.append({"phone_number_id": pid, "from": sender, "name": names.get(sender, ""), "id": str(m.get("id") or ""),
                                "text": text.strip(), "kind": kind, "ad_id": str(ref.get("source_id") or ""),
                                "ad_name": str(ref.get("headline") or ""), "ad_url": str(ref.get("source_url") or "")})
    return out


def connected(company: Company) -> bool:
    return bool(company.wa_phone_number_id and company.wa_token)


def can_write(conv: Conversation) -> bool:
    last = aware(conv.last_customer_at)
    return bool(last and datetime.now(timezone.utc) - last < WINDOW)


def _post(company: Company, body: dict) -> tuple[bool, str]:
    s = settings()
    url = f"https://graph.facebook.com/{s.wa_api_version}/{company.wa_phone_number_id}/messages"
    try:
        r = httpx.post(url, json={"messaging_product": "whatsapp", **body}, timeout=20,
                       headers={"Authorization": f"Bearer {decrypt(company.wa_token)}"})
    except httpx.HTTPError as exc:
        return False, f"WhatsApp did not answer: {exc.__class__.__name__}"
    if r.status_code >= 400:
        try:
            why = (r.json().get("error") or {}).get("message") or r.text[:200]
        except ValueError:
            why = r.text[:200]
        log.warning("whatsapp send failed for company %s: %s", company.id, why)
        return False, why
    try:
        return True, str(((r.json().get("messages") or [{}])[0]).get("id") or "")
    except ValueError:
        return True, ""


def send_text(company: Company, to: str, text: str) -> tuple[bool, str]:
    """(ok, message id or the reason it failed)."""
    if not connected(company):
        return False, "WhatsApp is not connected for this business."
    return _post(company, {"to": to, "type": "text", "text": {"body": text[:4000], "preview_url": False}})


def send_template(company: Company, to: str, name: str, language: str, params: list[str]) -> tuple[bool, str]:
    if not connected(company):
        return False, "WhatsApp is not connected for this business."
    template = {"name": name, "language": {"code": language or "en"}}
    if params:
        template["components"] = [{"type": "body", "parameters": [{"type": "text", "text": p} for p in params]}]
    return _post(company, {"to": to, "type": "template", "template": template})
