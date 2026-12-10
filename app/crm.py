"""Contacts, their timeline and their follow-ups: the parts every channel shares.

A call, a website chat, a WhatsApp message and a booking all end up here, so one
person shows as one contact with one history, whichever way they reached the business.
"""

import re
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Activity, Company, Contact, Task, utcnow
from .niches import niche


def phone_norm(text: str, country_code: str = "971") -> str:
    """Digits with the country code: '050 123 4567', '+971 50 123 4567' and '00971501234567' are one person."""
    digits = re.sub(r"\D", "", text or "")
    if not digits:
        return ""
    if digits.startswith("00"):
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) in (9, 10):          # a local UAE number
        digits = country_code + digits[1:]
    elif len(digits) == 9 and digits[0] in "5":                       # a UAE mobile said without the 0
        digits = country_code + digits
    return digits[:15]


def phone_said(digits: str) -> str:
    return f"+{digits}" if digits else ""


def stage_keys(company: Company) -> list[str]:
    return [s["key"] for s in (company.stages or niche(company.niche).stages)]


def booked_stage(company: Company) -> str:
    keys = stage_keys(company)
    return next((k for k in ("viewing", "test_drive", "booked") if k in keys), keys[min(1, len(keys) - 1)])


def find_contact(db: Session, company: Company, phone: str) -> Contact | None:
    p = phone_norm(phone, company.country_code)
    if not p:
        return None
    return db.scalar(select(Contact).where(Contact.company_id == company.id, Contact.phone == p))


def find_by_email(db: Session, company: Company, email: str) -> Contact | None:
    e = (email or "").strip().lower()
    if "@" not in e:
        return None
    return db.scalar(select(Contact).where(Contact.company_id == company.id, func.lower(Contact.email) == e).order_by(Contact.id))


def upsert_contact(db: Session, company: Company, *, name: str = "", phone: str = "", email: str = "",
                   source: str = "manual", interest: str = "", details: dict | None = None) -> Contact:
    """The contact with this phone number, made if new; new facts are added, nothing known is wiped."""
    p = phone_norm(phone, company.country_code)
    c = find_contact(db, company, p) if p else None
    if c is None:
        c = find_by_email(db, company, email)   # the same person writing again, known only by email
        if c is not None and p and not c.phone:
            c.phone = p
    if c is None:
        c = Contact(company_id=company.id, name=(name or "").strip()[:160], phone=p, email=(email or "").strip()[:200],
                    source=source, stage=stage_keys(company)[0], interest=(interest or "")[:300], details=dict(details or {}))
        db.add(c)
        db.flush()
        log(db, company.id, c.id, "created", f"New {niche(company.niche).contact.lower()} from {source}.")
        return c
    if name and (not c.name or c.name.lower() in {"caller", "visitor", "web visitor"}):
        c.name = name.strip()[:160]
    if email and not c.email:
        c.email = email.strip()[:200]
    if interest:
        c.interest = interest[:300]
    if details:
        c.details = {**(c.details or {}), **{k: v for k, v in details.items() if v}}
    return c


def log(db: Session, company_id: int, contact_id: int | None, kind: str, text: str, user_id: int | None = None) -> None:
    db.add(Activity(company_id=company_id, contact_id=contact_id, kind=kind, text=(text or "")[:4000], user_id=user_id))
    if contact_id:
        c = db.get(Contact, contact_id)
        if c:
            c.last_activity_at = utcnow()


def advance(db: Session, company: Company, contact: Contact, to: str, user_id: int | None = None) -> None:
    """Move a contact forward in the pipeline; a booking never pulls a closed deal backwards."""
    keys = stage_keys(company)
    if to not in keys or contact.stage == to:
        return
    here = keys.index(contact.stage) if contact.stage in keys else 0
    lost = keys[-1]
    if contact.stage == lost or keys.index(to) > here:
        set_stage(db, company, contact, to, user_id)


def set_stage(db: Session, company: Company, contact: Contact, to: str, user_id: int | None = None) -> None:
    labels = {s["key"]: s["label"] for s in (company.stages or niche(company.niche).stages)}
    if to not in labels or contact.stage == to:
        return
    contact.stage = to
    log(db, company.id, contact.id, "stage", f"Moved to {labels[to]}.", user_id)


def add_task(db: Session, company: Company, title: str, *, contact_id: int | None = None, due_at: datetime | None = None,
             source: str = "manual", ref: str = "", assigned_to: int | None = None) -> Task | None:
    """A follow-up. With a ref (a call or chat id) it is made once, however often the event repeats."""
    if ref and db.scalar(select(Task.id).where(Task.company_id == company.id, Task.ref == ref)):
        return None
    t = Task(company_id=company.id, contact_id=contact_id, title=title.strip()[:500], due_at=due_at, source=source, ref=ref,
             assigned_to=assigned_to)
    db.add(t)
    db.flush()
    if contact_id:
        log(db, company.id, contact_id, "task", f"Follow-up: {t.title}")
    return t
