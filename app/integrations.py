"""Every connection a business adds itself, each with a Test button. A connection is saved only after its test
passed, and its last test is shown, so the business knows it works before it counts on it.

    ai         its own AI key (see llm.py)
    whatsapp   WhatsApp Cloud API: phone number ID + access token
    meta       Facebook page (+ Instagram): page ID, Instagram ID, page token
    mailbox    the mailbox that gets lead emails (IMAP)
    email      its own email sending (SMTP): campaigns and receipts go from its own address
    payment    its payment link (Stripe, PayPal...): the AI sends it for deposits
    x          X (Twitter) posting: its own developer app keys (social.py)
    linkedin   LinkedIn posting: its own access token, profile or company page
    telegram   Telegram channel posting: its own bot, an admin of the channel
"""

from __future__ import annotations

import imaplib
import smtplib
import ssl
from datetime import datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import automation
from .models import Company
from .security import decrypt, encrypt

GRAPH = "https://graph.facebook.com/v21.0"

KINDS = {
    "ai": {"name": "AI model (your own key)", "what": "Your chats and WhatsApp answered on your own AI account, lowest cost or best quality."},
    "whatsapp": {"name": "WhatsApp Business", "what": "Messages to your WhatsApp number answered by the AI and kept in the Inbox."},
    "meta": {"name": "Facebook and Instagram", "what": "Lead ad forms become leads; Messenger and Instagram messages are answered."},
    "mailbox": {"name": "Lead emails", "what": "Emails from portals and marketplaces become leads and are answered at once."},
    "email": {"name": "Your email sending", "what": "Campaigns, receipts and summaries go from your own email address."},
    "payment": {"name": "Payment link", "what": "The AI sends your payment link to take deposits for bookings."},
    "x": {"name": "X (Twitter) posting", "what": "Your social posts also go out on your X account."},
    "linkedin": {"name": "LinkedIn posting", "what": "Your social posts also go out on your LinkedIn profile or company page."},
    "telegram": {"name": "Telegram channel", "what": "Your social posts also go out on your Telegram channel."},
}
SOCIAL_SECRETS = {"x": ("x_key", "x_secret", "x_token", "x_token_secret"), "linkedin": ("li_token",), "telegram": ("tg_token",)}


def _ok(detail: str) -> dict:
    return {"ok": True, "why": detail}


def _bad(why: str) -> dict:
    return {"ok": False, "why": why}


def _graph(path: str, token: str, fields: str) -> dict:
    r = httpx.get(f"{GRAPH}/{path}", params={"fields": fields}, headers={"Authorization": f"Bearer {token}"}, timeout=20)
    data = r.json() if r.headers.get("content-type", "").startswith(("application/json", "text/javascript")) else {}
    if r.status_code >= 400:
        msg = (data.get("error") or {}).get("message", f"Meta answered {r.status_code}.")
        raise ValueError(msg)
    return data


# ------------------------------------------------------------------ the tests

def test_whatsapp(phone_number_id: str, token: str) -> dict:
    pid = "".join(ch for ch in phone_number_id if ch.isdigit())
    if not pid or not token:
        return _bad("Type the phone number ID and the access token.")
    try:
        d = _graph(pid, token, "display_phone_number,verified_name,quality_rating")
    except Exception as exc:  # noqa: BLE001
        return _bad(_meta_words(str(exc)))
    return _ok(f"Connected: {d.get('display_phone_number', '')} ({d.get('verified_name', 'no name yet')}).")


def test_meta(page_id: str, ig_id: str, token: str) -> dict:
    page, ig = "".join(ch for ch in page_id if ch.isdigit()), "".join(ch for ch in ig_id if ch.isdigit())
    if not (page or ig) or not token:
        return _bad("Type the page ID (or Instagram ID) and the page access token.")
    said = []
    try:
        if page:
            said.append(f"page {_graph(page, token, 'name').get('name', page)}")
        if ig:
            said.append(f"Instagram @{_graph(ig, token, 'username').get('username', ig)}")
    except Exception as exc:  # noqa: BLE001
        return _bad(_meta_words(str(exc)))
    return _ok("Connected: " + " and ".join(said) + ".")


def _meta_words(why: str) -> str:
    low = why.lower()
    if "expired" in low:
        return "The token has expired. Make a new permanent token and paste it."
    if "permission" in low or "scope" in low:
        return f"The token is missing a permission: {why[:140]}"
    if "does not exist" in low or "unsupported get request" in low:
        return "That ID was not found with this token. Check the ID and that the token belongs to the same business."
    if "invalid oauth" in low or "malformed" in low or "cannot parse" in low:
        return "The token was refused. Copy it again in full."
    return f"Meta said: {why[:160]}"


def _host_ok(host: str) -> bool:
    return bool(host) and all(ch.isalnum() or ch in ".-" for ch in host) and "." in host and not host.endswith((".local", ".internal")) and host != "localhost"


def test_mailbox(host: str, user: str, password: str) -> dict:
    host = host.strip().lower()
    if not _host_ok(host) or not user or not password:
        return _bad("Type the mail server (e.g. imap.gmail.com), the email address and its app password.")
    try:
        box = imaplib.IMAP4_SSL(host, 993, timeout=15)
        box.login(user.strip(), password)
        box.select("INBOX", readonly=True)
        box.logout()
    except Exception as exc:  # noqa: BLE001
        return _bad(f"Could not sign in: {str(exc)[:140]}. Use an app password, not your normal one.")
    return _ok(f"Signed in to {user.strip()}. New lead emails are read every few minutes.")


def test_email(host: str, port: int, user: str, password: str, sender: str, send_to: str = "", name: str = "") -> dict:
    host = host.strip().lower()
    if not _host_ok(host) or not user or not password or "@" not in sender:
        return _bad("Type the mail server (e.g. smtp.gmail.com), the port, the login, its password and the From address.")
    try:
        with _smtp(host, port) as box:
            box.login(user.strip(), password)
            if send_to:
                from email.message import EmailMessage

                msg = EmailMessage()
                msg["From"], msg["To"], msg["Subject"] = f"{name or sender} <{sender}>", send_to, "Test: your email sending works"
                msg.set_content("This is a test from your dashboard. Campaigns and receipts will go from this address.")
                box.send_message(msg)
    except Exception as exc:  # noqa: BLE001
        return _bad(f"Could not send: {str(exc)[:140]}. Check the server, port (465 or 587) and app password.")
    return _ok(f"Works. A test email went to {send_to}." if send_to else "Works: signed in to the mail server.")


def _smtp(host: str, port: int):  # noqa: ANN202
    if int(port) == 465:
        return smtplib.SMTP_SSL(host, 465, timeout=20, context=ssl.create_default_context())
    box = smtplib.SMTP(host, int(port or 587), timeout=20)
    box.starttls(context=ssl.create_default_context())
    return box


def test_payment(link: str) -> dict:
    from . import site_import

    link = link.strip()
    if not link.startswith("https://"):
        return _bad("The payment link must start with https://")
    try:
        site_import.fetch(link)
    except Exception as exc:  # noqa: BLE001
        return _bad(f"The link does not open: {str(exc)[:140]}")
    return _ok("The link opens. The AI sends it when a deposit is needed.")


# ------------------------------------------------------------------ state, test, save, remove

def _secret(new: str, saved: str) -> str:
    if new.strip():
        return new.strip()
    try:
        return decrypt(saved) if saved else ""
    except Exception:  # noqa: BLE001
        return ""


def _social_values(c: Company, v: dict, kind: str) -> dict:
    """What was typed, with each empty secret filled from the saved one."""
    from . import social

    saved = social.keys(c)
    return {n: str(v.get(n) or "").strip() or saved.get(n, "") for n in SOCIAL_SECRETS[kind]}


def state(c: Company) -> list[dict]:
    from . import llm, social

    checks = c.checks or {}
    smtp = c.smtp or {}
    on = {
        "ai": llm.own(c) is not None,
        "whatsapp": bool(c.wa_phone_number_id and c.wa_token),
        "meta": bool((c.fb_page_id or c.ig_account_id) and c.fb_page_token),
        "mailbox": bool(c.imap_host and c.imap_user and c.imap_password),
        "email": bool(smtp.get("host") and c.smtp_password),
        "payment": bool(automation.get(c).get("payment_link")),
        **{k: v for k, v in social.connected(c).items() if k in SOCIAL_SECRETS},
    }
    sk, acc = social.keys(c), social.accounts(c)
    values = {
        "ai": {"provider": (c.ai or {}).get("provider", "")},
        "whatsapp": {"phone_number_id": c.wa_phone_number_id, "has_token": bool(c.wa_token)},
        "meta": {"page_id": c.fb_page_id, "ig_id": c.ig_account_id, "has_token": bool(c.fb_page_token)},
        "mailbox": {"host": c.imap_host, "user": c.imap_user, "has_password": bool(c.imap_password)},
        "email": {"host": smtp.get("host", ""), "port": smtp.get("port", 465), "user": smtp.get("user", ""), "from": smtp.get("from", ""),
                  "name": smtp.get("name", ""), "has_password": bool(c.smtp_password)},
        "payment": {"link": automation.get(c).get("payment_link", "")},
        "x": {"username": acc.get("x", {}).get("username", ""), "has_x": bool(sk.get("x_key"))},
        "linkedin": {"org": acc.get("linkedin", {}).get("org", ""), "name": acc.get("linkedin", {}).get("name", ""), "has_li": bool(sk.get("li_token"))},
        "telegram": {"chat": acc.get("telegram", {}).get("input", ""), "has_tg": bool(sk.get("tg_token"))},
    }
    return [{"key": k, **KINDS[k], "on": on[k], "values": values[k], "last_test": checks.get(k)} for k in KINDS]


def run_test(c: Company, kind: str, v: dict, owner_email: str = "") -> dict:
    smtp = c.smtp or {}
    if kind == "whatsapp":
        return test_whatsapp(str(v.get("phone_number_id") or c.wa_phone_number_id), _secret(str(v.get("token") or ""), c.wa_token))
    if kind == "meta":
        return test_meta(str(v.get("page_id") or c.fb_page_id), str(v.get("ig_id") or c.ig_account_id), _secret(str(v.get("token") or ""), c.fb_page_token))
    if kind == "mailbox":
        return test_mailbox(str(v.get("host") or c.imap_host), str(v.get("user") or c.imap_user), _secret(str(v.get("password") or ""), c.imap_password))
    if kind == "email":
        return test_email(str(v.get("host") or smtp.get("host", "")), _port(v.get("port") or smtp.get("port", 465)), str(v.get("user") or smtp.get("user", "")),
                          _secret(str(v.get("password") or ""), c.smtp_password), str(v.get("from") or smtp.get("from", "")),
                          owner_email if v.get("send_test") else "", str(v.get("name") or c.name))
    if kind == "payment":
        return test_payment(str(v.get("link") or ""))
    if kind in SOCIAL_SECRETS:
        from . import social

        k, acc = _social_values(c, v, kind), social.accounts(c)
        if kind == "x":
            return social.test_x(k)
        if kind == "linkedin":
            return social.test_linkedin(k["li_token"], str(v.get("org") if "org" in v else acc.get("linkedin", {}).get("org", "")))
        return social.test_telegram(k["tg_token"], str(v.get("chat") or acc.get("telegram", {}).get("input", "")))
    return _bad("Unknown connection.")


def _port(value) -> int:  # noqa: ANN001
    try:
        p = int(value)
    except (TypeError, ValueError):
        return 465
    return p if p in (25, 465, 587, 2525) else 465


def note(c: Company, kind: str, result: dict) -> None:
    checks = dict(c.checks or {})
    checks[kind] = {"ok": result["ok"], "why": result["why"][:200], "at": datetime.now(timezone.utc).isoformat()}
    c.checks = checks


def save(db: Session, c: Company, kind: str, v: dict, result: dict | None = None) -> None:
    """Called only after the test passed."""
    if kind in SOCIAL_SECRETS:
        from . import social

        result = result or {}
        social.set_keys(c, {**social.keys(c), **_social_values(c, v, kind)})
        if kind == "x":
            social.set_account(c, "x", {"username": result.get("username", "")})
        elif kind == "linkedin":
            org = "".join(ch for ch in str(v.get("org") or "") if ch.isdigit())
            social.set_account(c, "linkedin", {"author": result.get("author", ""), "name": result.get("name", ""), "org": org})
        else:
            social.set_account(c, "telegram", {"chat": result.get("chat", ""), "username": result.get("username", ""),
                                               "title": result.get("title", ""), "input": str(v.get("chat") or "").strip()[:120]})
        return
    if kind == "whatsapp":
        pid = "".join(ch for ch in str(v.get("phone_number_id") or c.wa_phone_number_id) if ch.isdigit())
        if db.scalar(select(Company.id).where(Company.wa_phone_number_id == pid, Company.id != c.id)):
            raise ValueError("That WhatsApp number is connected to another business.")
        c.wa_phone_number_id = pid
        if str(v.get("token") or "").strip():
            c.wa_token = encrypt(str(v["token"]).strip())
    elif kind == "meta":
        page = "".join(ch for ch in str(v.get("page_id") or c.fb_page_id) if ch.isdigit())
        ig = "".join(ch for ch in str(v.get("ig_id") or c.ig_account_id) if ch.isdigit())
        for column, value in ((Company.fb_page_id, page), (Company.ig_account_id, ig)):
            if value and db.scalar(select(Company.id).where(column == value, Company.id != c.id)):
                raise ValueError("That page or account is connected to another business.")
        c.fb_page_id, c.ig_account_id = page, ig
        if str(v.get("token") or "").strip():
            c.fb_page_token = encrypt(str(v["token"]).strip())
    elif kind == "mailbox":
        c.imap_host, c.imap_user = str(v.get("host") or c.imap_host).strip().lower(), str(v.get("user") or c.imap_user).strip()
        if str(v.get("password") or "").strip():
            c.imap_password = encrypt(str(v["password"]).strip())
    elif kind == "email":
        old = c.smtp or {}
        c.smtp = {"host": str(v.get("host") or old.get("host", "")).strip().lower(), "port": _port(v.get("port") or old.get("port", 465)),
                  "user": str(v.get("user") or old.get("user", "")).strip(), "from": str(v.get("from") or old.get("from", "")).strip(),
                  "name": str(v.get("name") or old.get("name", "")).strip()[:80]}
        if str(v.get("password") or "").strip():
            c.smtp_password = encrypt(str(v["password"]).strip())
    elif kind == "payment":
        cfg = dict(c.automation or {})
        cfg["payment_link"] = str(v.get("link") or "").strip()[:400]
        c.automation = cfg


def remove(c: Company, kind: str) -> None:
    if kind == "whatsapp":
        c.wa_phone_number_id, c.wa_token = "", ""
    elif kind == "meta":
        c.fb_page_id, c.ig_account_id, c.fb_page_token = "", "", ""
    elif kind == "mailbox":
        c.imap_host = c.imap_user = c.imap_password = ""
    elif kind == "email":
        c.smtp, c.smtp_password = {}, ""
    elif kind == "payment":
        cfg = dict(c.automation or {})
        cfg["payment_link"] = ""
        c.automation = cfg
    elif kind == "ai":
        c.ai, c.ai_key = {}, ""
    elif kind in SOCIAL_SECRETS:
        from . import social

        social.set_keys(c, {k: v for k, v in social.keys(c).items() if k not in SOCIAL_SECRETS[kind]})
        social.set_account(c, kind, None)
    checks = dict(c.checks or {})
    checks.pop(kind, None)
    c.checks = checks
