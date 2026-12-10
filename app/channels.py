"""Messages in and out on every channel a customer can write on: website chat,
WhatsApp, Facebook Messenger and Instagram. One inbox, one AI, whichever they use.
"""

import logging

import httpx

from . import whatsapp
from .config import settings
from .models import Company, Conversation
from .security import decrypt

log = logging.getLogger("channels")
NAMES = {"web": "Website", "whatsapp": "WhatsApp", "messenger": "Messenger", "instagram": "Instagram"}


def meta_connected(company: Company) -> bool:
    return bool(company.fb_page_token and (company.fb_page_id or company.ig_account_id))


def graph(method: str, path: str, token: str, **kw) -> tuple[bool, dict | str]:  # noqa: ANN003
    """One call to Meta's Graph API: (ok, json or the reason it failed)."""
    url = f"https://graph.facebook.com/{settings().wa_api_version}/{path.lstrip('/')}"
    try:
        r = httpx.request(method, url, timeout=20, headers={"Authorization": f"Bearer {token}"}, **kw)
    except httpx.HTTPError as exc:
        return False, f"Meta did not answer: {exc.__class__.__name__}"
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code >= 400:
        why = (data.get("error") or {}).get("message") or r.text[:200]
        log.warning("graph %s %s failed: %s", method, path, why)
        return False, why
    return True, data


def send_page_message(company: Company, to: str, text: str) -> tuple[bool, str]:
    """A Messenger or Instagram reply, through the business's page."""
    if not company.fb_page_token:
        return False, "Facebook and Instagram are not connected for this business."
    ok, out = graph("POST", "me/messages", decrypt(company.fb_page_token),
                    json={"recipient": {"id": to}, "messaging_type": "RESPONSE", "message": {"text": text[:1900]}})
    return (True, str(out.get("message_id") or "")) if ok else (False, str(out))


def can_write(conv: Conversation) -> bool:
    """Meta allows a free reply only within 24 hours of the customer's last message."""
    return conv.channel == "web" or whatsapp.can_write(conv)


def deliver(company: Company, conv: Conversation, text: str) -> tuple[bool, str]:
    """Send a reply on the conversation's own channel. The website chat reads its replies itself."""
    if conv.channel == "whatsapp":
        return whatsapp.send_text(company, conv.external_id, text)
    if conv.channel in {"messenger", "instagram"}:
        return send_page_message(company, conv.external_id, text)
    return True, ""


def page_events(payload: dict) -> tuple[list[dict], list[dict]]:
    """(messages, lead forms) from a Facebook page or Instagram webhook body.

    messages: {channel, account, from, id, text, kind}; leads: {page_id, leadgen_id, ad_id, form_id}.
    """
    channel = "instagram" if payload.get("object") == "instagram" else "messenger"
    messages, leads = [], []
    for entry in payload.get("entry") or []:
        account = str(entry.get("id") or "")
        for m in entry.get("messaging") or []:
            msg = m.get("message") or {}
            sender = str((m.get("sender") or {}).get("id") or "")
            if not msg or msg.get("is_echo") or not sender or sender == account:
                continue
            text = msg.get("text") or ""
            messages.append({"channel": channel, "account": account, "from": sender, "id": str(msg.get("mid") or ""),
                             "text": text.strip() or "[attachment]", "kind": "text" if text else "attachment", "name": ""})
        for change in entry.get("changes") or []:
            v = change.get("value") or {}
            if change.get("field") == "leadgen" and v.get("leadgen_id"):
                leads.append({"page_id": str(v.get("page_id") or account), "leadgen_id": str(v["leadgen_id"]),
                              "ad_id": str(v.get("ad_id") or ""), "form_id": str(v.get("form_id") or "")})
    return messages, leads
