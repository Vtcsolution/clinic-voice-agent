"""Who opened a demo: when, from where, on which browser and device.

One row per visitor, demo and kind of visit per half hour; coming back sooner only
adds to its count. The platform admin's own clicks are never recorded.
"""

import hashlib
import ipaddress
import logging
import re
import threading
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import settings
from .db import session
from .deps import COOKIE, client_ip
from .models import Call, Company, Contact, Conversation, LoginSession, Prospect, User, Visit
from .security import aware, token_id

log = logging.getLogger("visits")
AGAIN = timedelta(minutes=30)
KINDS = {"dashboard": "Opened the dashboard", "page": "Opened the AI agents page", "chat": "Chatted with the AI", "call": "Talked to the AI"}
BROWSERS = (("Edg", "Edge"), ("OPR", "Opera"), ("SamsungBrowser", "Samsung Internet"), ("Firefox", "Firefox"), ("FxiOS", "Firefox"),
            ("CriOS", "Chrome"), ("Chrome", "Chrome"), ("Safari", "Safari"))
SYSTEMS = (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Windows", "Windows"), ("Mac OS X", "Mac"), ("CrOS", "Chromebook"), ("Linux", "Linux"))
BOTS = re.compile(r"bot|crawl|spider|preview|facebookexternalhit|whatsapp|slack|telegram|curl|python|monitor|headless", re.I)


def browser(ua: str) -> str:
    return next((name for mark, name in BROWSERS if mark in ua), "Other")


def system(ua: str) -> str:
    return next((name for mark, name in SYSTEMS if mark in ua), "Other")


def device(ua: str) -> str:
    if "iPad" in ua or "Tablet" in ua:
        return "Tablet"
    return "Phone" if ("Mobi" in ua or "iPhone" in ua or "Android" in ua) else "Computer"


def _is_admin(db: Session, request: Request) -> bool:
    token = request.cookies.get(COOKIE)
    row = db.get(LoginSession, token_id(token)) if token else None
    user = db.get(User, row.user_id) if row else None
    return bool(user and user.role == "super")


def public_ip(ip: str) -> bool:
    try:
        return ipaddress.ip_address(ip).is_global
    except ValueError:
        return False


def locate(ip: str) -> tuple[str, str]:
    """(country, city) of an address, from a free lookup service. Empty when it cannot say."""
    r = httpx.get(f"https://ipwho.is/{ip}", params={"fields": "success,country,city"}, timeout=6)
    data = r.json() if r.status_code == 200 else {}
    return (str(data.get("country") or "")[:60], str(data.get("city") or "")[:80]) if data.get("success") else ("", "")


def _locate_later(visit_id: int, ip: str) -> None:
    def go() -> None:
        try:
            with session() as db:
                known = db.scalar(select(Visit).where(Visit.ip == ip, Visit.country != "").limit(1))
                country, city = (known.country, known.city) if known else locate(ip)
                v = db.get(Visit, visit_id)
                if v is not None and country:
                    v.country, v.city = country, city
        except Exception as exc:  # noqa: BLE001 - a visit without a place is still a visit
            log.info("no place for a visit: %s", exc)

    threading.Thread(target=go, daemon=True).start()


def record(db: Session, request: Request, company: Company | None, kind: str) -> Visit | None:
    """Note a visit to a demo. Real companies, bots and the platform admin are left out."""
    if company is None or not company.is_demo or kind not in KINDS:
        return None
    ua = request.headers.get("user-agent", "")[:400]
    if not ua or BOTS.search(ua) or _is_admin(db, request):
        return None
    ip = client_ip(request)
    who = hashlib.sha256(f"{ip}|{ua}".encode()).hexdigest()[:32]
    now = datetime.now(timezone.utc)
    last = db.scalar(select(Visit).where(Visit.company_id == company.id, Visit.visitor == who, Visit.kind == kind).order_by(Visit.id.desc()).limit(1))
    if last is not None and aware(last.last_at) > now - AGAIN:
        last.hits += 1
        last.last_at = now
        return last
    v = Visit(company_id=company.id, kind=kind, visitor=who, ip=ip[:60], browser=browser(ua), system=system(ua), device=device(ua),
              language=request.headers.get("accept-language", "").split(",")[0][:12], referrer=request.headers.get("referer", "")[:300], last_at=now)
    db.add(v)
    db.flush()
    if settings().geo_on and public_ip(ip):
        _locate_later(v.id, ip)
    return v


# ------------------------------------------------------------------ the admin's dashboard

def _days(n: int) -> list:
    today = datetime.now(timezone.utc).date()
    return [today - timedelta(days=i) for i in range(n - 1, -1, -1)]


def _per_day(db: Session, column, days: list, *where) -> list[int]:  # noqa: ANN001
    start = datetime.combine(days[0], datetime.min.time(), timezone.utc)
    counts: dict = {}
    for (at,) in db.execute(select(column).where(column >= start, *where)):
        if at is not None:
            d = aware(at).date()
            counts[d] = counts.get(d, 0) + 1
    return [counts.get(d, 0) for d in days]


def _top(rows: list[str], limit: int = 6) -> list[dict]:
    counts: dict[str, int] = {}
    for r in rows:
        counts[r or "Not known"] = counts.get(r or "Not known", 0) + 1
    return [{"label": k, "count": n} for k, n in sorted(counts.items(), key=lambda x: -x[1])[:limit]]


def dashboard(db: Session, days: int = 30) -> dict:
    span = _days(max(7, min(days, 90)))
    start = datetime.combine(span[0], datetime.min.time(), timezone.utc)
    count = lambda model, *where: db.scalar(select(func.count()).select_from(model).where(*where)) or 0  # noqa: E731
    companies = {c.id: c for c in db.scalars(select(Company))}
    demos = [c for c in companies.values() if c.is_demo]
    visits = list(db.scalars(select(Visit).where(Visit.created_at >= start).order_by(Visit.id.desc())))
    per_company = dict(db.execute(select(Visit.company_id, func.count()).group_by(Visit.company_id)).all())
    last_seen = dict(db.execute(select(Visit.company_id, func.max(Visit.last_at)).group_by(Visit.company_id)).all())
    real_call = Call.call_id.not_like("demo-%")
    calls = dict(db.execute(select(Call.company_id, func.count()).where(real_call).group_by(Call.company_id)).all())
    chats = dict(db.execute(select(Conversation.company_id, func.count()).where(Conversation.channel == "web").group_by(Conversation.company_id)).all())
    prospect_of = {p.company_id: p for p in db.scalars(select(Prospect).where(Prospect.company_id.is_not(None)))}

    # what a visitor told the AI in a demo: people added after the sample data
    told: dict[int, list[dict]] = {}
    ids = [c.id for c in demos]
    if ids:
        for x in db.scalars(select(Contact).where(Contact.company_id.in_(ids), Contact.source.in_(["call", "chat", "whatsapp"])).order_by(Contact.id.desc())):
            c = companies[x.company_id]
            if aware(x.created_at) > aware(c.created_at) + timedelta(seconds=90) and len(told.setdefault(c.id, [])) < 3:
                told[c.id].append({"name": x.name, "phone": x.phone, "email": x.email, "interest": x.interest})

    iso = lambda dt: aware(dt).isoformat() if dt else None  # noqa: E731
    sent = list(db.scalars(select(Prospect).where((Prospect.emailed_at.is_not(None)) | (Prospect.send_at.is_not(None))).order_by(Prospect.id.desc()).limit(60)))
    return {
        "days": len(span), "labels": [d.isoformat() for d in span],
        "totals": {
            "companies": len(companies) - len(demos), "demos": len(demos), "demos_opened": sum(1 for c in demos if per_company.get(c.id)),
            "visits": len(visits), "visitors": len({v.visitor for v in visits}),
            "emails": count(Prospect, Prospect.emailed_at >= start), "email_opened": count(Prospect, Prospect.emailed_at >= start, Prospect.email_opens > 0),
            "calls": count(Call, Call.started_at >= start, real_call), "chats": count(Conversation, Conversation.created_at >= start, Conversation.channel == "web"),
            "prospects": count(Prospect), "won": count(Prospect, Prospect.status == "won"),
        },
        "series": {
            "visits": _per_day(db, Visit.created_at, span),
            "calls": _per_day(db, Call.started_at, span, real_call),
            "chats": _per_day(db, Conversation.created_at, span, Conversation.channel == "web"),
            "emails": _per_day(db, Prospect.emailed_at, span),
            "demos": _per_day(db, Company.created_at, span, Company.is_demo.is_(True)),
        },
        "top": {"countries": _top([v.country for v in visits]), "browsers": _top([v.browser for v in visits]),
                "devices": _top([f"{v.device}, {v.system}" for v in visits]), "did": _top([KINDS[v.kind] for v in visits])},
        "visits": [{"id": v.id, "company_id": v.company_id, "company": companies[v.company_id].name if v.company_id in companies else "",
                    "did": KINDS.get(v.kind, v.kind), "kind": v.kind, "at": iso(v.created_at), "last_at": iso(v.last_at), "hits": v.hits,
                    "country": v.country, "city": v.city, "browser": v.browser, "system": v.system, "device": v.device, "ip": v.ip,
                    "language": v.language, "referrer": v.referrer,
                    "email": companies[v.company_id].prospect_email if v.company_id in companies else ""} for v in visits[:80]],
        "demos": [{"id": c.id, "name": c.name, "slug": c.slug, "created_at": iso(c.created_at), "email": c.prospect_email or (prospect_of[c.id].email if c.id in prospect_of else ""),
                   "phone": c.phone or (prospect_of[c.id].phone if c.id in prospect_of else ""), "visits": per_company.get(c.id, 0), "last_at": iso(last_seen.get(c.id)),
                   "calls": calls.get(c.id, 0), "chats": chats.get(c.id, 0), "told": told.get(c.id, []),
                   "pitched": bool(c.id in prospect_of and prospect_of[c.id].emailed_at)}
                  for c in sorted(demos, key=lambda c: (aware(last_seen[c.id]) if last_seen.get(c.id) else aware(c.created_at)), reverse=True)[:60]],
        "sent": [{"id": p.id, "name": p.name, "email": p.email, "at": iso(p.emailed_at), "send_at": iso(p.send_at), "opens": p.email_opens or 0,
                  "opened_at": iso(p.email_opened_at), "status": p.status} for p in sent],
    }
