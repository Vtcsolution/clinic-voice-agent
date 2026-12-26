"""New businesses: a real company with an owner login, or a ready demo workspace
for a prospect, filled with believable sample data for its niche."""

import re
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import crm, schedule
from .models import Appointment, Call, Company, Conversation, Item, MagicLink, Message, Task, User
from .niches import niche
from .security import new_token, token_id

DEMO_DAYS = 30


def slugify(db: Session, name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")[:60] or "business"
    slug, n = base, 2
    while db.scalar(select(Company.id).where(Company.slug == slug)):
        slug, n = f"{base}-{n}", n + 1
    return slug


def create_company(db: Session, *, name: str, niche_key: str, city: str = "Dubai", phone: str = "", email: str = "",
                   website: str = "", agent_name: str = "", is_demo: bool = False, prospect_email: str = "") -> Company:
    n = niche(niche_key)
    c = Company(
        slug=slugify(db, name), name=name.strip()[:160], niche=n.key, city=city or "Dubai", phone=phone, email=email, website=website,
        hours={k: [list(s) for s in v] for k, v in n.hours.items()}, slot_minutes=n.slot_minutes, stages=[dict(s) for s in n.stages],
        resources=[], agent_name=(agent_name or "Sara").strip()[:60], chat_key=secrets.token_urlsafe(16),
        is_demo=is_demo, prospect_email=prospect_email.strip().lower(),
        currency=n.currency, country_code=n.country_code, timezone=n.timezone,
    )
    db.add(c)
    db.flush()
    return c


def add_user(db: Session, company: Company | None, email: str, name: str = "", role: str = "owner", password_hash: str = "") -> User:
    u = User(company_id=company.id if company else None, email=email.strip().lower(), name=name.strip()[:120], role=role, password_hash=password_hash)
    db.add(u)
    db.flush()
    return u


def magic_link(db: Session, user: User, purpose: str = "demo", days: int = DEMO_DAYS) -> str:
    token = new_token()
    db.add(MagicLink(id=token_id(token), user_id=user.id, purpose=purpose, expires_at=datetime.now(timezone.utc) + timedelta(days=days)))
    return token


def _open_days(company: Company, count: int) -> list:
    d, out = schedule.now(company).date(), []
    while len(out) < count:
        d += timedelta(days=1)
        if schedule.spans(company, d):
            out.append(d)
    return out


def seed(db: Session, company: Company) -> None:
    """Sample data that makes the demo look like a business a week into using it."""
    n = niche(company.niche)
    company.resources = list(n.sample_resources)
    company.knowledge = n.sample_knowledge
    for it in n.sample_items:
        db.add(Item(company_id=company.id, title=it["title"], price=it.get("price", 0), price_note=it.get("price_note", ""),
                    category=it.get("category", ""), details=dict(it.get("details") or {}), minutes=it.get("minutes", 0)))
    db.flush()
    contacts = []
    for i, s in enumerate(n.sample_contacts):
        c = crm.upsert_contact(db, company, name=s["name"], phone=s["phone"], source=s["source"], interest=s["interest"], details=s["details"])
        c.stage, c.lead_status, c.value = s["stage"], s["lead_status"], s["value"]
        c.last_activity_at = datetime.now(timezone.utc) - timedelta(hours=3 + i * 7)
        contacts.append(c)
    days = _open_days(company, 3)
    booked_stage = crm.booked_stage(company)
    people = company.resources or [""]
    slot = 0
    for c in contacts:
        if c.stage in {booked_stage, "offer", "quote", "regular"} or c.lead_status == "hot":
            d = days[slot % len(days)]
            span = schedule.spans(company, d)[0]
            minute = span[0] + 60 * (1 + slot)
            db.add(Appointment(company_id=company.id, contact_id=c.id, resource=people[slot % len(people)], day=d,
                               time=f"{minute // 60:02d}:{minute % 60:02d}", minutes=company.slot_minutes, what=c.interest[:300] or n.booking,
                               source=c.source))
            crm.log(db, company.id, c.id, "booking", f"{n.booking} booked: {c.interest}, {schedule.day_said(d)} (by {c.source}).")
            slot += 1
    for i, c in enumerate(contacts[:2]):
        db.add(Call(company_id=company.id, call_id=f"demo-{company.id}-{i}", contact_id=c.id, direction="inbound",
                    from_number=f"+{c.phone}", started_at=datetime.now(timezone.utc) - timedelta(hours=5 + i * 20), duration_sec=95 + i * 70,
                    summary=f"{c.name} called about: {c.interest}. The agent answered their questions" +
                            (" and booked them in." if c.lead_status == "hot" else " and saved the details for the team."),
                    lead_status=c.lead_status, caller_name=c.name, caller_phone=c.phone, reason=c.interest, booked=c.lead_status == "hot",
                    transcript=f"Agent: Thank you for calling {company.name}, this is {company.agent_name}. How can I help you today?\nUser: Hi, {c.interest.lower()}."))
        crm.log(db, company.id, c.id, "call", f"Inbound call: {c.interest}")
    wa = next((c for c in contacts if c.source == "whatsapp"), None)
    if wa:
        conv = Conversation(company_id=company.id, contact_id=wa.id, channel="whatsapp", external_id=wa.phone, visitor_name=wa.name, unread=1,
                            last_customer_at=datetime.now(timezone.utc) - timedelta(hours=2))
        db.add(conv)
        db.flush()
        db.add(Message(conversation_id=conv.id, role="customer", text=f"Hi, {wa.interest.lower()}?"))
        db.add(Message(conversation_id=conv.id, role="ai", text=f"Hi {wa.name.split()[0]}, thanks for messaging {company.name}. "
                                                                    "I can help with that. What day would suit you?"))
    for c in contacts:
        if c.lead_status == "follow_up":
            db.add(Task(company_id=company.id, contact_id=c.id, title=f"Call back {c.name.split()[0]}: {c.interest}", source="demo",
                        due_at=datetime.now(timezone.utc) + timedelta(hours=4)))
    from . import social

    social.seed_demo(db, company)
