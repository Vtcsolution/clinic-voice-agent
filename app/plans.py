"""Plans, this month's use, and the limits that protect the bill.

A demo and a trial are capped low, so a link passed around cannot run up call and
AI costs. The platform admin sets a company's plan and the day it is paid until.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import schedule
from .models import Call, Company, Conversation, Message, User
from .security import aware

TRIAL_DAYS = 14
CURRENCY = "USD"
# price: the monthly fee (hosting, minutes, replies, updates, support); setup: paid once. The same prices the website and Sara quote.
PLANS: dict[str, dict] = {
    "demo": {"label": "Demo", "price": 0, "setup": 0, "call_minutes": 5, "ai_replies": 30, "users": 3},   # a short test, then "contact support"
    "trial": {"label": "Free trial", "price": 0, "setup": 0, "call_minutes": 60, "ai_replies": 500, "users": 3},
    "starter": {"label": "Starter", "price": 79, "setup": 299, "call_minutes": 60, "ai_replies": 1500, "users": 2},
    "growth": {"label": "Growth", "price": 139, "setup": 499, "call_minutes": 300, "ai_replies": 5000, "users": 5},
    "pro": {"label": "Pro", "price": 199, "setup": 799, "call_minutes": 1000, "ai_replies": 20000, "users": 20},
    "ended": {"label": "Ended", "price": 0, "setup": 0, "call_minutes": 0, "ai_replies": 0, "users": 20},
}
# What each plan does, in plain words, for the Plan page. A higher plan has everything of the one before it.
_BASE = ["The AI answers your calls and chats, day and night", "It books sessions and appointments into your calendar", "Reminders before every booking, so fewer no-shows",
         "Follow-up with every lead until they answer", "WhatsApp, website chat, Messenger and Instagram in one inbox", "Every call recorded, with a summary and a lead score"]
_AUTO = ["Auto call: the AI calls your new leads by itself", "Social media: the AI writes your posts and they go out on Facebook, Instagram, LinkedIn, X and Telegram at the best times", "Follow-up calls and messages go out by themselves", "Campaigns to your contacts on WhatsApp", "Reports: which ad or source brings paying customers"]
_FIND = ["We find new companies and customers for you, with their contact details, automatically", "The AI calls them, explains your offer and books a session with you",
         "Missed and cold leads are called again at the best time", "Your own set-up and training by our team"]
FEATURES = {"starter": _BASE, "growth": _BASE + _AUTO, "pro": _BASE + _AUTO + _FIND}

PAID = ("starter", "growth", "pro")


def plan_key(company: Company) -> str:
    """The plan in force today: a trial ends after 14 days, a paid plan when it is no longer paid."""
    if company.is_demo:
        return "demo"
    today = schedule.now(company).date()
    if company.plan in PAID:
        return company.plan if company.paid_until is None or company.paid_until >= today else "ended"
    made = aware(company.created_at) or datetime.now(timezone.utc)
    return "trial" if datetime.now(timezone.utc) - made < timedelta(days=TRIAL_DAYS) else "ended"


def month_start(company: Company) -> datetime:
    clock = schedule.now(company)
    return clock.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


def usage(db: Session, company: Company) -> dict:
    since = month_start(company)
    seconds = db.scalar(select(func.coalesce(func.sum(Call.duration_sec), 0)).where(
        Call.company_id == company.id, Call.created_at >= since, Call.purpose != TEAM_TEST, ~Call.call_id.like("demo-%"))) or 0
    convs = select(Conversation.id).where(Conversation.company_id == company.id)
    replies = db.scalar(select(func.count()).select_from(Message).where(
        Message.conversation_id.in_(convs), Message.role == "ai", Message.created_at >= since)) or 0
    users = db.scalar(select(func.count()).select_from(User).where(User.company_id == company.id, User.active.is_(True))) or 0
    return {"call_minutes": -(-int(seconds) // 60), "ai_replies": replies, "users": users}


TEAM_TEST = "Our team's test"     # a demo call made by our own team: not counted against the demo's test (nor are the sample calls, "demo-...")


def limit_note() -> str:
    """What a demo shows once its free test is used up."""
    from .config import settings

    s = settings()
    return (f"The free test of this demo is used up. To keep testing or to go live, please contact the {s.brand} support team "
            f"on WhatsApp +{s.contact_whatsapp} (https://wa.me/{s.contact_whatsapp})"
            + (f" or by email at {s.contact_email}" if s.contact_email else "") + ".")


def seconds_left(db: Session, company: Company) -> int | None:
    """Call seconds a demo may still use (None: not a demo)."""
    if not company.is_demo:
        return None
    since = month_start(company)
    used = db.scalar(select(func.coalesce(func.sum(Call.duration_sec), 0)).where(
        Call.company_id == company.id, Call.created_at >= since, Call.purpose != TEAM_TEST, ~Call.call_id.like("demo-%"))) or 0
    return max(0, PLANS["demo"]["call_minutes"] * 60 - int(used))


def state(db: Session, company: Company) -> dict:
    key = plan_key(company)
    plan, used = PLANS[key], usage(db, company)
    left = None
    if key == "trial":
        made = aware(company.created_at) or datetime.now(timezone.utc)
        left = max(0, TRIAL_DAYS - (datetime.now(timezone.utc) - made).days)
    return {"key": key, "label": plan["label"], "price": plan["price"], "limits": {k: plan[k] for k in ("call_minutes", "ai_replies", "users")},
            "used": used, "paid_until": company.paid_until.isoformat() if company.paid_until else None, "trial_days_left": left,
            "calls_ok": used["call_minutes"] < plan["call_minutes"], "chats_ok": used["ai_replies"] < plan["ai_replies"]}


def calls_ok(db: Session, company: Company) -> bool:
    return usage(db, company)["call_minutes"] < PLANS[plan_key(company)]["call_minutes"]


def chats_ok(db: Session, company: Company) -> bool:
    return usage(db, company)["ai_replies"] < PLANS[plan_key(company)]["ai_replies"]


def users_ok(db: Session, company: Company) -> bool:
    return usage(db, company)["users"] < PLANS[plan_key(company)]["users"]
