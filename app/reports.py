"""What the AI agents did for the business, where the leads came from, and the weekly email."""

import html
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import crm, schedule
from .config import settings
from .models import AdCost, Appointment, Call, Company, Contact, Conversation, Item, Message, User
from .niches import niche

AI = ("call", "chat", "whatsapp", "messenger", "instagram")
MINUTES_PER_CHAT = 6       # what a person would spend on one chat, for "hours saved"
SOURCE_NAMES = {"call": "Phone calls", "chat": "Website chat", "whatsapp": "WhatsApp", "messenger": "Messenger", "instagram": "Instagram",
                "ad": "Meta ads", "portal": "Portals", "form": "Website form", "manual": "Added by hand", "import": "Import",
                "walk_in": "Walk-in", "referral": "Referral", "demo": "Demo request"}


def results(db: Session, company: Company, days: int = 30) -> dict:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    cid = company.id
    count = lambda model, *where: db.scalar(select(func.count()).select_from(model).where(model.company_id == cid, *where)) or 0  # noqa: E731
    leads = count(Contact, Contact.created_at >= since)
    calls = count(Call, Call.created_at >= since)
    call_seconds = db.scalar(select(func.coalesce(func.sum(Call.duration_sec), 0)).where(Call.company_id == cid, Call.created_at >= since)) or 0
    convs = select(Conversation.id).where(Conversation.company_id == cid)
    ai_replies = db.scalar(select(func.count()).select_from(Message).where(Message.conversation_id.in_(convs), Message.role == "ai",
                                                                            Message.created_at >= since)) or 0
    chats = db.scalar(select(func.count(func.distinct(Message.conversation_id))).where(
        Message.conversation_id.in_(convs), Message.role == "customer", Message.created_at >= since)) or 0
    booked = list(db.scalars(select(Appointment).where(Appointment.company_id == cid, Appointment.created_at >= since, Appointment.status != "cancelled")))
    by_ai = [a for a in booked if a.source in AI]
    prices = {i.id: i.price for i in db.scalars(select(Item).where(Item.company_id == cid))}
    days_of = lambda a: (a.end_day - a.day).days if a.end_day else 1  # noqa: E731
    ai_value = sum((prices.get(a.item_id) or 0) * days_of(a) for a in by_ai)
    keys = crm.stage_keys(company)
    won = db.scalar(select(func.coalesce(func.sum(Contact.value), 0)).where(Contact.company_id == cid, Contact.stage == keys[-2],
                                                                           Contact.updated_at >= since)) or 0
    after_hours = 0
    for c in db.scalars(select(Call).where(Call.company_id == cid, Call.created_at >= since, Call.started_at.is_not(None))):
        local = c.started_at.replace(tzinfo=c.started_at.tzinfo or timezone.utc).astimezone(schedule.now(company).tzinfo)
        if not any(a <= local.hour * 60 + local.minute < b for a, b in schedule.spans(company, local.date())):
            after_hours += 1
    hours_saved = round((int(call_seconds) / 60 + chats * MINUTES_PER_CHAT) / 60, 1)
    n = niche(company.niche)
    return {
        "days": days, "leads": leads, "calls": calls, "call_minutes": int(call_seconds) // 60, "chats": chats, "ai_replies": ai_replies,
        "bookings": len(booked), "bookings_by_ai": len(by_ai), "ai_booking_value": ai_value, "won_value": int(won),
        "after_hours_calls": after_hours, "hours_saved": hours_saved,
        "hot": count(Contact, Contact.created_at >= since, Contact.lead_status == "hot"),
        "no_shows": count(Appointment, Appointment.created_at >= since, Appointment.status == "no_show"),
        "confirmed": count(Appointment, Appointment.created_at >= since, Appointment.reminder_status == "confirmed"),
        "rating": round(float(db.scalar(select(func.avg(Contact.rating)).where(Contact.company_id == cid, Contact.rating > 0)) or 0), 1),
        "ratings": count(Contact, Contact.rating > 0),
        "words": {"bookings": n.bookings, "contacts": n.contacts},
    }


def sources(db: Session, company: Company, days: int = 30) -> dict:
    """Leads, bookings and money per source and per ad, with the cost per lead when the spend was typed in."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    keys = crm.stage_keys(company)
    people = list(db.scalars(select(Contact).where(Contact.company_id == company.id, Contact.created_at >= since)))
    booked = {cid for (cid,) in db.execute(select(Appointment.contact_id).where(Appointment.company_id == company.id, Appointment.status != "cancelled"))}
    spend = {c.key: c.spend for c in db.scalars(select(AdCost).where(AdCost.company_id == company.id))}

    def table(key_of, name_of) -> list[dict]:  # noqa: ANN001
        rows: dict[str, dict] = {}
        for c in people:
            k = key_of(c)
            if not k:
                continue
            r = rows.setdefault(k, {"key": k, "name": name_of(c, k), "leads": 0, "hot": 0, "booked": 0, "won": 0, "value": 0})
            r["leads"] += 1
            r["hot"] += c.lead_status == "hot"
            r["booked"] += c.id in booked
            if c.stage == keys[-2]:
                r["won"] += 1
                r["value"] += c.value
        out = sorted(rows.values(), key=lambda r: -r["leads"])
        for r in out:
            r["spend"] = spend.get(r["key"], 0)
            r["cost_per_lead"] = round(r["spend"] / r["leads"]) if r["spend"] and r["leads"] else 0
            r["cost_per_booking"] = round(r["spend"] / r["booked"]) if r["spend"] and r["booked"] else 0
        return out

    return {"days": days, "currency": company.currency,
            "sources": table(lambda c: f"source:{c.source}", lambda c, k: SOURCE_NAMES.get(c.source, c.source)),
            "ads": table(lambda c: f"ad:{c.ad_id or c.ad_name or c.campaign}" if (c.ad_id or c.ad_name or c.campaign) else "",
                         lambda c, k: " / ".join(x for x in (c.campaign, c.ad_name) if x) or f"Ad {c.ad_id}")}


# ------------------------------------------------------------------ email

def own_mail(company: Company | None) -> dict | None:
    """The business's own email sending, if it set one up (Integrations)."""
    if company is None or not (company.smtp or {}).get("host") or not company.smtp_password:
        return None
    from .security import decrypt

    try:
        return {**company.smtp, "password": decrypt(company.smtp_password)}
    except Exception:  # noqa: BLE001
        return None


def mail_ready(company: Company | None = None) -> bool:
    s = settings()
    return bool(own_mail(company)) or bool(s.smtp_host and s.smtp_from)


def send_mail(to: list[str], subject: str, body_html: str, company: Company | None = None) -> bool:
    """From the business's own address when it set one up, else from the platform's."""
    s = settings()
    mine = own_mail(company)
    if not to or not (mine or (s.smtp_host and s.smtp_from)):
        return False
    msg = EmailMessage()
    sender = f"{mine.get('name') or company.name} <{mine['from']}>" if mine else f"{s.brand} <{s.smtp_from}>"
    msg["From"], msg["To"], msg["Subject"] = sender, ", ".join(to), subject
    msg.set_content("Open this email in an app that shows HTML.")
    msg.add_alternative(body_html, subtype="html")
    if mine:
        from .integrations import _smtp

        with _smtp(mine["host"], int(mine.get("port") or 465)) as box:
            box.login(mine["user"], mine["password"])
            box.send_message(msg)
        return True
    with smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=30, context=ssl.create_default_context()) as box:
        if s.smtp_user:
            box.login(s.smtp_user, s.smtp_password)
        box.send_message(msg)
    return True


def weekly_html(company: Company, r: dict) -> str:
    cur = company.currency
    rows = [
        ("New " + r["words"]["contacts"].lower(), r["leads"]), ("Hot leads", r["hot"]), ("Calls answered by the AI", r["calls"]),
        ("Of them outside opening hours", r["after_hours_calls"]), ("Chats answered by the AI", r["chats"]),
        (f"{r['words']['bookings']} made", r["bookings"]), ("Of them booked by the AI", r["bookings_by_ai"]),
        ("Worth", f"{cur} {r['ai_booking_value']:,}" if r["ai_booking_value"] else "-"), ("Hours your team saved", r["hours_saved"]),
    ]
    cells = "".join(f'<tr><td style="padding:8px 0;color:#475867">{html.escape(str(k))}</td>'
                    f'<td style="padding:8px 0;text-align:right;font-weight:700">{html.escape(str(v))}</td></tr>' for k, v in rows)
    base = settings().public_base_url
    return (f'<div style="font-family:Arial,sans-serif;max-width:520px;margin:auto;color:#0f1f2b">'
            f'<h2 style="margin:0 0 4px">{html.escape(company.name)}: your week</h2>'
            f'<p style="color:#7b8a97;margin:0 0 16px">What your AI agents did in the last 7 days.</p>'
            f'<table style="width:100%;border-collapse:collapse">{cells}</table>'
            f'<p style="margin:20px 0"><a href="{base}/app#results" style="background:#0e6f63;color:#fff;padding:10px 18px;border-radius:8px;'
            f'text-decoration:none;font-weight:700">Open the dashboard</a></p></div>')


def send_weekly(db: Session) -> int:
    """Monday morning, the business's own time: one email to the owners, once a week."""
    sent = 0
    if not mail_ready():
        return 0
    for company in db.scalars(select(Company).where(Company.active.is_(True), Company.is_demo.is_(False))):
        clock = schedule.now(company)
        if clock.weekday() != 0 or clock.hour < 8 or company.last_report_on == clock.date():
            continue
        from .automation import get

        company.last_report_on = clock.date()
        if not get(company)["report_on"]:
            continue
        owners = [u.email for u in db.scalars(select(User).where(User.company_id == company.id, User.role == "owner", User.active.is_(True)))
                  if "@" in u.email and not u.email.endswith(".demo")]
        try:
            sent += send_mail(owners, f"{company.name}: what your AI agents did this week", weekly_html(company, results(db, company, 7)))
        except (OSError, smtplib.SMTPException):
            continue
    return sent
