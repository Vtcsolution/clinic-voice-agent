"""Pages anyone can open: the landing page, sign-in, each business's page (talk to
its call agent, chat with its chat agent), and the website chat bubble's endpoints."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import automation, chat, demo, leads, panels, voice
from ..config import settings
from ..deps import COOKIE, Limiter, client_ip, db_session
from ..models import Appointment, Company, Contact, Conversation, Message, User
from ..niches import NICHES, niche
from ..schedule import hours_said
from ..security import new_token

WEB = Path(__file__).resolve().parent.parent / "web"
router = APIRouter()
chat_limit = Limiter(40, 10 * 60)     # messages per visitor per 10 minutes
start_limit = Limiter(30, 60 * 60)    # new chats per address per hour


def page(name: str) -> FileResponse:
    return FileResponse(WEB / name, headers={"Cache-Control": "no-cache"})


@router.get("/")
def home() -> FileResponse:
    return page("index.html")


@router.get("/login")
def login_page() -> FileResponse:
    return page("login.html")


@router.get("/app")
def app_page(request: Request):
    if not request.cookies.get(COOKIE):
        return RedirectResponse("/login", status_code=303)
    # The script's address changes whenever the file does, so a browser never keeps an old copy after an update.
    html = (WEB / "app.html").read_text(encoding="utf-8")
    for name in ("app.js", "ui.css"):
        html = html.replace(f"/static/{name}", f"/static/{name}?v={int((WEB / 'assets' / name).stat().st_mtime)}")
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


@router.get("/demo")
def demo_page() -> FileResponse:
    return page("demo.html")


@router.get("/check/{slug}")
def check_page(slug: str) -> FileResponse:
    return page("check.html")


@router.get("/c/{slug}")
def business_page(slug: str) -> FileResponse:
    return page("business.html")


@router.get("/widget.js")
def widget() -> FileResponse:
    return FileResponse(WEB / "assets" / "widget.js", media_type="application/javascript", headers={"Cache-Control": "public, max-age=300"})


@router.get("/health")
def health() -> dict:
    return {"ok": True}


@router.get("/api/public/niches")
def niches() -> dict:
    s = settings()
    return {"brand": s.brand, "contact_email": s.contact_email, "pixel": s.meta_pixel_id,
            "niches": [{"key": n.key, "label": n.label, "pitch": n.pitch} for n in NICHES.values()]}


def _company(db: Session, slug: str) -> Company:
    c = db.scalar(select(Company).where(Company.slug == slug, Company.active.is_(True)))
    if c is None:
        raise HTTPException(status_code=404, detail="Not found.")
    return c


@router.get("/api/public/business/{slug}")
def business(slug: str, db: Session = Depends(db_session)) -> dict:
    c = _company(db, slug)
    n = niche(c.niche)
    return {"name": c.name, "niche": n.key, "niche_label": n.label, "agent": c.agent_name, "city": c.city, "hours": hours_said(c),
            "name_check": n.name_check, "booking": n.booking, "item": n.item, "demo_lines": n.demo_lines, "is_demo": c.is_demo, "chat_key": c.chat_key,
            "voice": voice.web_call_config(db, c), "brand": settings().brand,
            "show_call": panels.has(c, "calls"), "show_chat": panels.has(c, "chat")}


# ------------------------------------------------------------------ the chat bubble

def _by_key(db: Session, key: str) -> Company:
    c = db.scalar(select(Company).where(Company.chat_key == key, Company.active.is_(True)))
    if c is None:
        raise HTTPException(status_code=404, detail="Not found.")
    return c


class StartIn(BaseModel):
    visitor: str = Field(default="", max_length=80)
    lang: str = Field(default="", max_length=5)


@router.post("/chat/{key}/start")
def chat_start(key: str, body: StartIn, request: Request, db: Session = Depends(db_session)) -> dict:
    c = _by_key(db, key)
    visitor = body.visitor if len(body.visitor) >= 30 else ""
    known = visitor and db.scalar(select(Conversation.id).where(Conversation.company_id == c.id, Conversation.channel == "web",
                                                                 Conversation.external_id == visitor))
    if not known:
        if not start_limit.ok(client_ip(request)):
            raise HTTPException(status_code=429, detail="Too many chats. Try again later.")
        visitor = new_token()
    first = c.greeting.strip() if c.greeting.strip() and "calling" not in c.greeting.lower() else \
        f"Hi, I'm {c.agent_name} from {c.name}. How can I help you today?"
    if body.lang.lower().startswith("ar"):
        first = f"مرحباً، أنا {c.agent_name} من {c.name}. كيف أقدر أساعدك اليوم؟"
    return {"visitor": visitor, "name": c.name, "agent": c.agent_name, "greeting": first,
            "messages": _messages(db, c, visitor, 0) if known else []}


def _messages(db: Session, c: Company, visitor: str, after: int) -> list[dict]:
    conv = db.scalar(select(Conversation).where(Conversation.company_id == c.id, Conversation.channel == "web", Conversation.external_id == visitor))
    if conv is None:
        return []
    rows = db.scalars(select(Message).where(Message.conversation_id == conv.id, Message.id > after, Message.role != "note").order_by(Message.id))
    return [{"id": m.id, "from": "me" if m.role == "customer" else "them", "text": m.text} for m in rows]


class SayIn(BaseModel):
    visitor: str = Field(min_length=30, max_length=80)
    text: str = Field(min_length=1, max_length=1000)
    after: int = 0


@router.post("/chat/{key}/send")
def chat_send(key: str, body: SayIn, request: Request, db: Session = Depends(db_session)) -> dict:
    c = _by_key(db, key)
    if not chat_limit.ok(f"{body.visitor}|{client_ip(request)}"):
        raise HTTPException(status_code=429, detail="Please slow down a little.")
    conv = chat.conversation(db, c, "web", body.visitor, "")
    chat.add(db, conv, "customer", body.text.strip())
    automation.respond(db, c, conv)
    return {"messages": _messages(db, c, body.visitor, body.after), "ai_on": conv.ai_on}


@router.get("/chat/{key}/messages")
def chat_poll(key: str, visitor: str, after: int = 0, db: Session = Depends(db_session)) -> dict:
    """New messages, e.g. a person from the team answering."""
    c = _by_key(db, key)
    if len(visitor) < 30:
        raise HTTPException(status_code=404, detail="Not found.")
    return {"messages": _messages(db, c, visitor, after)}


# ------------------------------------------------------------------ the calendar feed

def _ics(text: str) -> str:
    return (text or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


@router.get("/cal/{token}.ics")
def calendar_feed(token: str, person: str = "", db: Session = Depends(db_session)) -> Response:
    """Bookings as a calendar that Google, Apple and Outlook can subscribe to. The address is the key."""
    from datetime import datetime, timedelta, timezone

    c = db.scalar(select(Company).where(Company.cal_token == token, Company.active.is_(True))) if len(token) >= 16 else None
    if c is None:
        raise HTTPException(status_code=404, detail="Not found.")
    today = datetime.now(timezone.utc).date()
    q = select(Appointment).where(Appointment.company_id == c.id, Appointment.status == "booked",
                                  Appointment.day >= today - timedelta(days=30)).order_by(Appointment.day, Appointment.time).limit(2000)
    if person:
        q = q.where(Appointment.resource == person)
    rows = list(db.scalars(q))
    people = {x.id: x for x in db.scalars(select(Contact).where(Contact.id.in_({a.contact_id for a in rows if a.contact_id})))} if rows else {}
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:-//{settings().brand}//CRM//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
           f"X-WR-CALNAME:{_ics(c.name)} bookings", f"X-WR-TIMEZONE:{c.timezone}", "REFRESH-INTERVAL;VALUE=DURATION:PT15M", "X-PUBLISHED-TTL:PT15M"]
    for a in rows:
        who = people.get(a.contact_id or 0)
        name = (who.name if who else "") or "Customer"
        out += ["BEGIN:VEVENT", f"UID:booking-{a.id}@{c.slug}", f"DTSTAMP:{stamp}"]
        if a.end_day:   # a rental: whole days
            out += [f"DTSTART;VALUE=DATE:{a.day:%Y%m%d}", f"DTEND;VALUE=DATE:{a.end_day + timedelta(days=1):%Y%m%d}"]
        else:
            start = datetime.combine(a.day, datetime.strptime(a.time, "%H:%M").time())
            end = start + timedelta(minutes=a.minutes or 30)
            out += [f"DTSTART;TZID={c.timezone}:{start:%Y%m%dT%H%M%S}", f"DTEND;TZID={c.timezone}:{end:%Y%m%dT%H%M%S}"]
        notes = "\n".join(x for x in (f"Phone: +{who.phone}" if who and who.phone else "", f"With: {a.resource}" if a.resource and not a.resource.startswith("car:") else "",
                                      f"Booked by: {a.source}") if x)
        out += [f"SUMMARY:{_ics(name)}: {_ics(a.what)}", f"DESCRIPTION:{_ics(notes)}", f"LOCATION:{_ics(c.address or c.name)}", "END:VEVENT"]
    out.append("END:VCALENDAR")
    return Response("\r\n".join(out) + "\r\n", media_type="text/calendar; charset=utf-8", headers={"Cache-Control": "private, max-age=300"})


# ------------------------------------------------------------------ "make my own demo" (the page your ads send people to)

demo_limit = Limiter(4, 60 * 60)         # demos per address per hour
HOUSE = "house_company"


def house(db: Session) -> Company:
    """Your own company inside the platform: people who ask for a demo become its leads."""
    row = voice.stored(db, HOUSE)
    c = db.get(Company, int(row)) if row.isdigit() else None
    if c is None:
        s = settings()
        c = demo.create_company(db, name=s.brand, niche_key="services", email=s.contact_email, agent_name="Sara")
        c.plan, c.knowledge = "pro", niche("services").sample_knowledge
        from ..models import Item

        for it in niche("services").sample_items:
            db.add(Item(company_id=c.id, title=it["title"], price=it.get("price", 0), price_note=it.get("price_note", ""),
                        category=it.get("category", ""), details=dict(it.get("details") or {}), minutes=it.get("minutes", 0)))
        voice.store(db, HOUSE, str(c.id))
        db.flush()
    return c


class DemoIn(BaseModel):
    business: str = Field(min_length=2, max_length=160)
    niche: str
    name: str = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=7, max_length=30)
    email: str = Field(default="", max_length=200)
    site: str = Field(default="", max_length=300)
    city: str = Field(default="Dubai", max_length=80)
    ad: str = Field(default="", max_length=200)          # utm_campaign or the ad's name, from the page address
    website: str = Field(default="", max_length=200)     # a trap: people never see this field


@router.post("/demo/start")
def demo_start(body: DemoIn, request: Request, db: Session = Depends(db_session)) -> dict:
    """A visitor from an ad gets their own demo in a minute, and becomes a lead in your own CRM."""
    if body.website:
        return {"ok": True, "link": f"{settings().public_base_url}/"}
    if body.niche not in NICHES:
        raise HTTPException(status_code=422, detail="Pick your kind of business.")
    if not demo_limit.ok(client_ip(request)):
        raise HTTPException(status_code=429, detail="Too many demos from here. Try again in an hour.")
    email = body.email.strip().lower()
    if email and ("@" not in email or db.scalar(select(User.id).where(User.email == email))):
        email = ""    # a known or odd email: the demo still opens, just without that login
    c = demo.create_company(db, name=body.business, niche_key=body.niche, city=body.city, phone=body.phone, email=email,
                            website=body.site.strip(), is_demo=True, prospect_email=email)
    demo.seed(db, c)
    read = False
    if body.site.strip() and settings().anthropic_api_key:
        from .. import site_import

        try:
            with db.begin_nested():
                site_import.read_into(db, c, body.site.strip())
            read = True
        except Exception:  # noqa: BLE001  the sample data stays
            pass
    u = demo.add_user(db, c, email or f"demo-{c.slug}@{c.slug}.demo", body.name, "owner")
    token = demo.magic_link(db, u, "demo", days=demo.DEMO_DAYS)
    base = settings().public_base_url
    h = house(db)
    leads.take(db, h, name=body.name, phone=body.phone, email_addr=email, origin="the demo page", source="ad" if body.ad else "form",
               message=f"Made a demo for {body.business} ({niche(body.niche).label}, {body.city}): {base}/c/{c.slug}", campaign=body.ad,
               details={"company": body.business, "need": niche(body.niche).label})
    return {"ok": True, "link": f"{base}/go/{token}", "page": f"{base}/c/{c.slug}", "read_site": read}



# ------------------------------------------------------------------ the free brand name check

check_limit = Limiter(12, 60 * 60)   # checks per address per hour: each one uses the records account


class CheckIn(BaseModel):
    brand: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(default="", max_length=200)
    phone: str = Field(default="", max_length=30)
    industry: str = Field(default="", max_length=120)
    ad: str = Field(default="", max_length=200)
    website: str = Field(default="", max_length=200)     # a trap: people never see this field


@router.post("/check/{key}/run")
def run_check(key: str, body: CheckIn, request: Request, db: Session = Depends(db_session)) -> dict:
    """A visitor checks a brand name: they see the risk at once, get it by email, and become a lead with the result on them."""
    from .. import reports, trademark

    c = _by_key(db, key)
    if not niche(c.niche).name_check:
        raise HTTPException(status_code=404, detail="Not found.")
    if body.website:
        return {"risk": "unknown", "words": trademark.WORDS["unknown"], "matches": [], "total": 0, "name": body.brand}
    email = body.email.strip().lower()
    if "@" not in email and len(body.phone.strip()) < 7:
        raise HTTPException(status_code=422, detail="Add your email so we can send you the result.")
    if not check_limit.ok(client_ip(request)):
        raise HTTPException(status_code=429, detail="Too many checks from here. Try again in an hour.")
    result = trademark.check(db, body.brand)
    said = {"high": "high risk", "medium": "needs a closer look", "low": "no direct match", "unknown": "to be checked by hand"}[result["risk"]]
    contact = leads.take(db, c, name=body.name, phone=body.phone, email_addr=email if "@" in email else "",
                         message=f"Name check: {result['name']}, {said}", origin="the free name check", source="ad" if body.ad else "form",
                         campaign=body.ad, details={"brand": result["name"], "risk": result["risk"], "industry": body.industry.strip()})
    if contact is not None:
        from .. import crm

        crm.advance(db, c, contact, "checked")
        contact.lead_status = "hot" if result["risk"] == "high" else contact.lead_status or "follow_up"
        if result["risk"] == "unknown":
            crm.add_task(db, c, f"Check the name {result['name']} by hand and send {body.name} the result", contact_id=contact.id, source="auto",
                         ref=f"check:{contact.id}:{trademark.plain(result['name'])}")
    if "@" in email and reports.mail_ready():
        try:
            reports.send_mail([email], f"Your name check: {result['name']}", trademark.result_html(c.name, result, f"{settings().public_base_url}/c/{c.slug}"))
        except Exception:  # noqa: BLE001  the result is on the screen; the email is a copy
            pass
    return result
