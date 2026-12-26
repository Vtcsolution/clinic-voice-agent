"""What the people who got a demo do in it: signed in, opened a page, chatted, called, wrote back.

The Greatodeal website reads this list (routes/partner.py) and tells its admin. Real companies are never followed,
and neither is our own team looking at a demo (the platform admin, or a browser that came in by the website's "look" link).
"""

from datetime import datetime, timedelta, timezone

from fastapi import Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import visits
from .config import settings
from .models import Company, DemoEvent

LOOK = "gd_look"                    # a cookie on the browser of our own team: what it does in a demo is not counted
AGAIN = timedelta(minutes=30)       # the same thing again within this time is not said twice
PAGES = {"overview": "Overview", "pipeline": "Pipeline", "contacts": "Contacts", "contact": "A contact", "inbox": "Inbox", "calls": "AI calls",
         "calendar": "Appointments", "tasks": "Follow-ups", "items": "Services", "reminders": "Reminders", "results": "Results", "sources": "Ads and sources",
         "campaigns": "Campaigns", "social": "Social media", "automation": "Automation", "team": "Team", "settings": "Settings", "plan": "Plan"}


def mark_ours(response: Response) -> None:
    response.set_cookie(LOOK, "1", max_age=90 * 86400, httponly=True, samesite="lax", secure=settings().public_base_url.startswith("https://"), path="/")


def ours(db: Session, request: Request | None) -> bool:
    """Our own team, or a machine: not the business the demo was made for."""
    if request is None:
        return False
    ua = request.headers.get("user-agent", "")
    return bool(request.cookies.get(LOOK)) or not ua or bool(visits.BOTS.search(ua)) or visits._is_admin(db, request)


def note(db: Session, company: Company | None, kind: str, text: str, request: Request | None = None, once: bool = False) -> None:
    if company is None or not company.is_demo or ours(db, request):
        return
    text = " ".join(text.split())[:400]
    if once:
        last = db.scalar(select(DemoEvent).where(DemoEvent.company_id == company.id, DemoEvent.kind == kind, DemoEvent.text == text).order_by(DemoEvent.id.desc()).limit(1))
        at = last.created_at if last else None
        if at is not None and (at if at.tzinfo else at.replace(tzinfo=timezone.utc)) > datetime.now(timezone.utc) - AGAIN:
            return
    db.add(DemoEvent(company_id=company.id, kind=kind, text=text))


def said(text: str) -> str:
    text = " ".join(text.split())
    return f'"{text[:200]}{"..." if len(text) > 200 else ""}"'


def since(db: Session, after: int, limit: int = 300) -> list[dict]:
    rows = db.scalars(select(DemoEvent).where(DemoEvent.id > after).order_by(DemoEvent.id).limit(limit)).all()
    return [{"id": r.id, "demo": r.company_id, "kind": r.kind, "text": r.text, "at": r.created_at.isoformat() if r.created_at else ""} for r in rows]
