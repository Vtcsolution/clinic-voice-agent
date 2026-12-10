"""Leads that arrive without a conversation: Meta lead forms, website forms, and
portal emails (Property Finder, Bayut, Dubizzle and others). Each becomes a contact,
is answered at once (automation.on_new_lead) and joins the follow-ups.
"""

import email
import imaplib
import logging
import re
from email.header import decode_header, make_header
from email.message import Message as Mail

from sqlalchemy.orm import Session

from . import automation, channels, crm
from .models import Company, Contact
from .security import decrypt

log = logging.getLogger("leads")
PORTALS = {"propertyfinder": "Property Finder", "bayut": "Bayut", "dubizzle": "Dubizzle", "houza": "Houza", "yallamotor": "YallaMotor",
           "dubicars": "DubiCars", "carswitch": "CarSwitch", "fresha": "Fresha", "okadoc": "Okadoc", "facebook": "Facebook", "google": "Google"}


def take(db: Session, company: Company, *, name: str = "", phone: str = "", email_addr: str = "", message: str = "", origin: str = "form",
         source: str = "form", ad_id: str = "", ad_name: str = "", campaign: str = "", details: dict | None = None) -> Contact | None:
    """Save a lead. A person already known is updated and noted, not answered twice."""
    if not (crm.phone_norm(phone, company.country_code) or email_addr.strip()):
        return None
    known = (crm.find_contact(db, company, phone) if phone else None) or crm.find_by_email(db, company, email_addr)
    contact = crm.upsert_contact(db, company, name=name, phone=phone, email=email_addr, source=source, interest=message[:300], details=details)
    if ad_id or ad_name or campaign:
        contact.ad_id, contact.ad_name, contact.campaign = ad_id or contact.ad_id, ad_name[:200] or contact.ad_name, campaign[:200] or contact.campaign
    if not contact.lead_status:
        contact.lead_status = "follow_up"
    crm.log(db, company.id, contact.id, "created" if known is None else "note",
            f"Enquiry from {origin}{': ' + message[:500] if message else ''}")
    if known is None:
        automation.on_new_lead(db, company, contact, origin)
    else:
        crm.add_task(db, company, f"{contact.name or 'A known contact'} sent a new enquiry from {origin}", contact_id=contact.id, source="auto")
    return contact


# ------------------------------------------------------------------ Meta lead forms

def from_meta_form(db: Session, company: Company, leadgen_id: str, ad_id: str = "") -> Contact | None:
    """Read the answers of a Facebook or Instagram lead form (the webhook only says a form was filled in)."""
    ok, data = channels.graph("GET", leadgen_id, decrypt(company.fb_page_token),
                              params={"fields": "field_data,ad_id,ad_name,campaign_name,form_id,platform"})
    if not ok:
        crm.add_task(db, company, f"A lead form was filled in but could not be read ({data}). Check the Facebook connection.", source="auto",
                     ref=f"leadgen:{leadgen_id}")
        return None
    answers = {str(f.get("name") or "").lower(): " ".join(str(v) for v in f.get("values") or []) for f in data.get("field_data") or []}
    name = answers.pop("full_name", "") or " ".join(x for x in (answers.pop("first_name", ""), answers.pop("last_name", "")) if x)
    phone = answers.pop("phone_number", "") or answers.pop("phone", "") or answers.pop("whatsapp_number", "")
    mail = answers.pop("email", "")
    rest = "; ".join(f"{k.replace('_', ' ')}: {v}" for k, v in answers.items() if v)
    where = "Instagram" if str(data.get("platform") or "").lower().startswith("ig") else "Facebook"
    return take(db, company, name=name, phone=phone, email_addr=mail, message=rest, origin=f"{where} lead ad", source="ad",
                ad_id=str(data.get("ad_id") or ad_id), ad_name=str(data.get("ad_name") or ""), campaign=str(data.get("campaign_name") or ""))


# ------------------------------------------------------------------ portal emails

PHONE = re.compile(r"(?:\+|00)?\d[\d\s().-]{7,17}\d")
MAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
LABELS = {
    "name": ("name", "full name", "client name", "customer name", "lead name", "contact name", "your name"),
    "phone": ("phone", "mobile", "telephone", "tel", "contact number", "phone number", "mobile number", "whatsapp"),
    "email": ("email", "e-mail", "email address"),
    "message": ("message", "comments", "comment", "enquiry", "inquiry", "note", "notes"),
    "ref": ("reference", "ref", "property reference", "listing reference", "property ref", "listing", "property", "car", "vehicle"),
}


def parse_email(sender: str, subject: str, body: str) -> dict | None:
    """Name, phone, email, message and reference out of a lead notification email, whatever portal sent it."""
    text = re.sub(r"<(br|/p|/div|/tr|/td|/li|/h\d)[^>]*>", "\n", body, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"&nbsp;", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    found: dict[str, str] = {}
    for i, line in enumerate(lines):
        m = re.match(r"^([A-Za-z -]{2,30})\s*:\s*(.*)$", line)
        label, value = (m.group(1).strip().lower(), m.group(2).strip()) if m else (line.rstrip(":").strip().lower(), "")
        for key, names in LABELS.items():
            if label in names and key not in found:
                value = value or (lines[i + 1] if i + 1 < len(lines) else "")
                if value:
                    found[key] = value
    whole = "\n".join(lines)
    phone = found.get("phone") or next((p for p in PHONE.findall(whole) if 9 <= len(re.sub(r"\D", "", p)) <= 14), "")
    own = sender.lower()
    mail = found.get("email") or next((m for m in MAIL.findall(whole) if m.lower() not in own and "noreply" not in m.lower() and "no-reply" not in m.lower()), "")
    if not phone and not mail:
        return None
    low = f"{sender} {subject}".lower()
    portal = next((label for key, label in PORTALS.items() if key in low), "") or "email"
    return {"name": found.get("name", "")[:120], "phone": phone, "email": mail, "portal": portal,
            "message": " ".join(x for x in (found.get("ref", ""), found.get("message", "")) if x)[:500] or subject[:300]}


def _text_of(msg: Mail) -> str:
    parts = [p for p in msg.walk() if p.get_content_type() in {"text/plain", "text/html"} and not p.get_filename()]
    parts.sort(key=lambda p: p.get_content_type() != "text/plain")
    for p in parts:
        raw = p.get_payload(decode=True) or b""
        text = raw.decode(p.get_content_charset() or "utf-8", errors="replace")
        if text.strip():
            return text
    return ""


def read_mailbox(db: Session, company: Company, imap=imaplib.IMAP4_SSL, limit: int = 30) -> int:  # noqa: ANN001
    """New (unread) emails of the business's leads mailbox become leads. Read emails are left alone."""
    box = imap(company.imap_host, 993)
    made = 0
    try:
        box.login(company.imap_user, decrypt(company.imap_password))
        box.select("INBOX")
        _, data = box.search(None, "UNSEEN")
        for num in (data[0] or b"").split()[:limit]:
            _, parts = box.fetch(num, "(RFC822)")   # reading marks it as seen
            raw = next((p[1] for p in parts if isinstance(p, tuple)), None)
            if not raw:
                continue
            msg = email.message_from_bytes(raw)
            subject = str(make_header(decode_header(msg.get("Subject", ""))))
            sender = str(make_header(decode_header(msg.get("From", ""))))
            lead = parse_email(sender, subject, _text_of(msg))
            if lead and take(db, company, name=lead["name"], phone=lead["phone"], email_addr=lead["email"], message=lead["message"],
                             origin=lead["portal"], source="portal"):
                made += 1
    finally:
        try:
            box.logout()
        except Exception:  # noqa: BLE001
            pass
    return made


# ------------------------------------------------------------------ matching a new listing to old leads

def _number(text: str) -> float:
    """'2.2M', '90k', '85,000' -> a number; 0 if there is none."""
    m = re.search(r"(\d[\d,]*\.?\d*)\s*(m|million|k|thousand)?", str(text or "").lower())
    if not m:
        return 0
    n = float(m.group(1).replace(",", "") or 0)
    return n * {"m": 1e6, "million": 1e6, "k": 1e3, "thousand": 1e3}.get(m.group(2) or "", 1)


def matches(contacts: list[Contact], item) -> list[Contact]:  # noqa: ANN001
    """Open leads whose wishes fit this property or car: purpose, area or model, bedrooms and budget."""
    d = item.details or {}
    out = []
    for c in contacts:
        w = c.details or {}
        wants = f"{c.interest} {' '.join(str(v) for v in w.values())}".lower()
        purpose = str(d.get("purpose") or "").lower()
        if purpose and w.get("purpose"):
            want = str(w["purpose"]).lower()
            if not (purpose[:3] in want or (purpose == "sale" and ("buy" in want or "invest" in want))):
                continue
        score = 0
        for key in ("area", "model", "make", "type"):
            v = str(d.get(key) or "").lower()
            if v and v in wants:
                score += 2
        beds = str(d.get("bedrooms") or "")
        if beds and str(w.get("bedrooms") or "") == beds:
            score += 1
        budget = _number(w.get("budget", ""))
        if budget and item.price:
            if item.price > budget * 1.1:
                continue
            score += 1
        if score >= 2:
            out.append(c)
    return out
