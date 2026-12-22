"""The Greatodeal website asks for a ready demo: a business said yes on the phone, so its own
workspace is made here, trained with what is known about it, with a login (email and password)
the website then emails to it. The website runs everything from its own admin: demos, their training,
the keys of this engine. Answered: the website on the same server (a direct local call, never one that
came through the web server), or a caller that knows the shared key (PARTNER_KEY)."""

import hmac
import secrets
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import demo, keys, panels, plans, trail, voice
from ..config import settings
from ..deps import db_session
from ..models import Company, Item, User
from ..niches import NICHES
from ..security import hash_password

router = APIRouter(prefix="/api/partner")

# words in the kind of business -> the niche whose agents, pages and sample data fit it
NICHE_WORDS = [
    ("clinic", ("dental", "dentist", "clinic", "doctor", "medical", "physio", "chiropract", "veterin", "optic", "skin", "laser", "health")),
    ("salon", ("salon", "spa", "barber", "beauty", "nail", "hair", "lash", "massage")),
    ("real_estate", ("real estate", "estate agen", "property", "realt", "letting")),
    ("cars", ("car ", "cars", "auto", "vehicle", "dealer", "garage")),
    ("boats", ("boat", "yacht", "charter")),
    ("hotel", ("hotel", "resort", "guest house", "hostel", "bed and breakfast")),
    ("restaurant", ("restaurant", "cafe", "catering", "bakery", "bar ")),
    ("home", ("plumb", "electric", "clean", "roof", "hvac", "landscap", "handyman", "pest", "builder", "contractor", "removal", "locksmith")),
    ("fitness", ("gym", "fitness", "yoga", "pilates", "personal train")),
    ("education", ("school", "tutor", "academy", "nursery", "college", "training", "course")),
    ("travel", ("travel", "tour", "safari")),
]
# country -> money, dialling code (the niches default to the UAE)
PLACES = {
    "US": ("USD", "1"), "CA": ("CAD", "1"), "GB": ("GBP", "44"), "IE": ("EUR", "353"), "AU": ("AUD", "61"), "NZ": ("NZD", "64"),
    "AE": ("AED", "971"), "SA": ("SAR", "966"), "SG": ("SGD", "65"),
}
NAMES = {"united states": "US", "usa": "US", "canada": "CA", "united kingdom": "GB", "uk": "GB", "ireland": "IE", "australia": "AU",
         "new zealand": "NZ", "united arab emirates": "AE", "uae": "AE", "saudi arabia": "SA", "singapore": "SG"}


def niche_for(kind: str, wanted: str = "") -> str:
    if wanted in NICHES:
        return wanted
    words = f" {(kind or '').lower()} "
    return next((key for key, hints in NICHE_WORDS if any(h in words for h in hints)), "services")


def is_local(request: Request) -> bool:
    """A call made on the server itself, straight to this program. Anything from outside passes the web
    server first, which always adds the visitor's address to the request, so it never counts as local."""
    host = request.client.host if request.client else ""
    passed_on = any(request.headers.get(h) for h in ("x-forwarded-for", "x-real-ip", "forwarded"))
    return host in ("127.0.0.1", "::1") and not passed_on


def key_ok(request: Request, x_partner_key: str = Header(default="")) -> None:
    if is_local(request):
        return
    want = settings().partner_key
    if not want:
        raise HTTPException(status_code=503, detail="The website connection is not set up: add its key on Connections.")
    if not hmac.compare_digest(want.encode(), (x_partner_key or "").encode()):
        raise HTTPException(status_code=401, detail="Wrong key.")


class DemoIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    email: str = Field(min_length=5, max_length=200)
    kind: str = Field(default="", max_length=120)       # "dental practices", "law firms"...
    niche: str = Field(default="", max_length=40)
    city: str = Field(default="", max_length=80)
    country: str = Field(default="", max_length=60)     # a two-letter code or the name
    timezone: str = Field(default="", max_length=60)
    phone: str = Field(default="", max_length=40)
    website: str = Field(default="", max_length=300)
    contact_name: str = Field(default="", max_length=120)
    agent_name: str = Field(default="Sara", max_length=60)
    brief: str = Field(default="", max_length=6000)
    panels: list[str] = Field(default_factory=list, max_length=10)
    # True: no demo unless its website was read (every page) and its assistants trained with it; nothing is kept
    require_site: bool = False


def _zone(name: str) -> str:
    try:
        ZoneInfo(name)
        return name
    except Exception:  # noqa: BLE001  an unknown zone: the niche's own stays
        return ""


# what the website may set from its own admin: the chat AI, the voice platform and the payment links of the plans
OPEN_GROUPS = ("chat", "voice", "pay")


def _status(db: Session) -> dict:
    s = settings()
    agents = sum(1 for n in NICHES.values() if voice.stored(db, voice.agent_key(n.key)))
    return {"ok": True, "brand": s.brand, "chat": bool(s.anthropic_api_key), "voice_key": bool(s.retell_api_key), "voice_public_key": bool(s.retell_public_key),
            "voice_agents": agents, "voice_agents_of": len(NICHES), "voice": bool(s.retell_api_key and s.retell_public_key) and agents == len(NICHES),
            "demos": db.scalar(select(func.count(Company.id)).where(Company.is_demo.is_(True))) or 0, "base": s.public_base_url}


@router.get("/ping", dependencies=[Depends(key_ok)])
def ping(db: Session = Depends(db_session)) -> dict:
    return _status(db)


class KeysIn(BaseModel):
    values: dict[str, str] = Field(default_factory=dict)


@router.put("/connections/{key}", dependencies=[Depends(key_ok)])
def save_connection(key: str, body: KeysIn, db: Session = Depends(db_session)) -> dict:
    """The chat AI key or the voice platform keys, typed on the website's admin. Empty fields are left as they are."""
    if key not in OPEN_GROUPS:
        raise HTTPException(status_code=404, detail="No such connection.")
    keys.save(db, key, {k: str(v)[:400] for k, v in body.values.items()})
    return _status(db)


@router.post("/voice/setup", dependencies=[Depends(key_ok)])
def setup_voice(db: Session = Depends(db_session)) -> dict:
    """Makes (or updates) the call agents on the voice platform, one per kind of business."""
    try:
        voice.setup_agents()
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    db.expire_all()
    return _status(db)


class TrainIn(BaseModel):
    brief: str = Field(default="", max_length=6000)
    agent_name: str = Field(default="", max_length=60)


def _demo(db: Session, company_id: int) -> Company:
    c = db.get(Company, company_id)
    if c is None or not c.is_demo:
        raise HTTPException(status_code=404, detail="No such demo.")
    return c


@router.get("/demos/{company_id}", dependencies=[Depends(key_ok)])
def one_demo(company_id: int, db: Session = Depends(db_session)) -> dict:
    c = _demo(db, company_id)
    return {"ok": True, "id": c.id, "name": c.name, "niche": c.niche, "brief": c.brief or "", "agent_name": c.agent_name,
            "page": f"{settings().public_base_url}/c/{c.slug}"}


@router.put("/demos/{company_id}/train", dependencies=[Depends(key_ok)])
def train(company_id: int, body: TrainIn, db: Session = Depends(db_session)) -> dict:
    """What the demo's agents know about the business. Works at once: the next chat message and the next call use it."""
    c = _demo(db, company_id)
    c.brief = body.brief.strip()
    if body.agent_name.strip():
        c.agent_name = body.agent_name.strip()[:60]
    return {"ok": True, "brief": c.brief, "agent_name": c.agent_name}


@router.post("/demos/{company_id}/open", dependencies=[Depends(key_ok)])
def open_link(company_id: int, db: Session = Depends(db_session)) -> dict:
    """A one-click link into the demo's dashboard, for the website's admin to look at it (one day)."""
    c = _demo(db, company_id)
    u = db.scalar(select(User).where(User.company_id == c.id, User.role == "owner").order_by(User.id))
    if u is None:
        raise HTTPException(status_code=404, detail="That demo has no login.")
    return {"ok": True, "link": f"{settings().public_base_url}/go/{demo.magic_link(db, u, 'look', days=1)}"}


def _read_site(db: Session, company: Company, url: str, required: bool) -> dict:
    """Every page of its website read into the workspace: services, prices, hours, facts. The chat and the phone
    assistant answer from these. required: a failure stops the demo (and nothing of it is kept)."""
    from .. import site_import

    try:
        with db.begin_nested():
            return site_import.read_into(db, company, url)
    except Exception as exc:  # noqa: BLE001
        if required:
            raise HTTPException(status_code=422, detail=f"Website not read, so no demo yet: {str(exc)[:200]}") from exc
        return {"error": str(exc)[:200]}


@router.post("/demo", dependencies=[Depends(key_ok)])
def make_demo(body: DemoIn, db: Session = Depends(db_session)) -> dict:
    """Makes the demo workspace (or finds the one this email already has) and gives a fresh password and one-click link."""
    email = body.email.strip().lower()
    if "@" not in email:
        raise HTTPException(status_code=422, detail="That is not an email address.")
    user = db.scalar(select(User).where(User.email == email))
    company = db.get(Company, user.company_id) if user and user.company_id else None
    if user is not None and (company is None or not company.is_demo):
        raise HTTPException(status_code=409, detail="That email already has a real account.")
    if body.require_site and not body.website.strip():
        raise HTTPException(status_code=422, detail="No website to read: the demo is made only after its website is read.")
    password = secrets.token_urlsafe(9)
    read = None
    made = company is None
    if company is None:
        company = demo.create_company(db, name=body.name, niche_key=niche_for(body.kind, body.niche), city=body.city or "", phone=body.phone,
                                      email=email, website=body.website, agent_name=body.agent_name, is_demo=True, prospect_email=email)
        code = NAMES.get(body.country.strip().lower(), body.country.strip().upper())
        if code in PLACES:
            company.currency, company.country_code = PLACES[code]
        if _zone(body.timezone.strip()):
            company.timezone = body.timezone.strip()
        if body.city.strip():
            company.city = body.city.strip()
        demo.seed(db, company)
        # The sample services, prices, staff and policies of the niche would be said to callers as if they were this
        # business's own. They go; only what its own website says comes back. With nothing read, the assistant takes
        # the details and says the team will confirm.
        for item in list(db.scalars(select(Item).where(Item.company_id == company.id))):
            db.delete(item)
        company.resources, company.knowledge = [], ""
        db.flush()
        if body.website.strip():
            read = _read_site(db, company, body.website.strip(), body.require_site)
        user = demo.add_user(db, company, email, body.contact_name or "Owner", "owner", hash_password(password))
    else:
        untrained = not (company.knowledge or "").strip() and db.scalar(select(Item.id).where(Item.company_id == company.id).limit(1)) is None
        if body.require_site and untrained:
            # made earlier without its website: read now, before a new login goes out
            read = _read_site(db, company, body.website.strip(), True)
        user.password_hash, user.active = hash_password(password), True
    if body.brief.strip():
        company.brief = body.brief.strip()
    if made and not (read and read.get("hours")):
        # the niche's usual hours stand in so bookings can be tried; they are not this business's real ones
        company.brief = (company.brief + "\nThe opening hours in the facts are a stand-in for this demo. If someone asks when you are open, "
                         "say the team will confirm the exact hours; you can still offer the times the booking tool returns.").strip()
    company.panels = panels.clean(body.panels)
    token = demo.magic_link(db, user, "demo", days=demo.DEMO_DAYS)
    base = settings().public_base_url
    return {"ok": True, "id": company.id, "made": made, "niche": company.niche, "link": f"{base}/go/{token}", "login": f"{base}/login",
            "page": f"{base}/c/{company.slug}", "email": email, "password": password, "days": demo.DEMO_DAYS, "site": read}


@router.get("/activity", dependencies=[Depends(key_ok)])
def activity(after: int = 0, db: Session = Depends(db_session)) -> dict:
    """What the people of the demos did since the event numbered `after`: the website asks every minute and tells its admin."""
    events = trail.since(db, max(0, after))
    return {"ok": True, "events": events, "last": events[-1]["id"] if events else max(0, after)}



# ------------------------------------------------------------------ closing the deal: pilot, paid plan, numbers

def _ours(db: Session, company_id: int) -> Company:
    """A workspace this website made (a demo, or a demo that became real): the only ones it may change."""
    c = db.get(Company, company_id)
    if c is None or not (c.is_demo or c.prospect_email):
        raise HTTPException(status_code=404, detail="No such workspace.")
    return c


@router.get("/plans", dependencies=[Depends(key_ok)])
def plan_list() -> dict:
    """The paid plans with their price, what they include and the pay link, for the offer and the pilot emails."""
    links = settings().pay_links
    return {"ok": True, "currency": "AED",
            "plans": [{"key": k, "label": plans.PLANS[k]["label"], "price": plans.PLANS[k]["price"], "features": plans.FEATURES[k],
                       "call_minutes": plans.PLANS[k]["call_minutes"], "ai_replies": plans.PLANS[k]["ai_replies"], "users": plans.PLANS[k]["users"],
                       "pay_link": links.get(k, "")} for k in plans.PAID]}


class PlanIn(BaseModel):
    plan: str = Field(max_length=20)
    days: int = Field(ge=1, le=400)
    # True: the days are added to what is still paid (a renewal); False: they count from today (a pilot)
    extend: bool = False


@router.post("/companies/{company_id}/plan", dependencies=[Depends(key_ok)])
def set_plan(company_id: int, body: PlanIn, db: Session = Depends(db_session)) -> dict:
    """A pilot or a payment: the workspace becomes real (no more demo caps), on this plan until the day given.
    Gives the links the business needs to put it on its own website and to sign in."""
    from datetime import timedelta

    from .. import schedule

    if body.plan not in plans.PAID:
        raise HTTPException(status_code=422, detail="Unknown plan.")
    c = _ours(db, company_id)
    today = schedule.now(c).date()
    start = c.paid_until if body.extend and c.paid_until and c.paid_until > today else today
    c.plan, c.paid_until, c.is_demo, c.active = body.plan, start + timedelta(days=body.days), False, True
    u = db.scalar(select(User).where(User.company_id == c.id, User.role == "owner").order_by(User.id))
    base = settings().public_base_url
    return {"ok": True, "plan": c.plan, "label": plans.PLANS[c.plan]["label"], "paid_until": c.paid_until.isoformat(),
            "page": f"{base}/c/{c.slug}", "login": f"{base}/login", "email": u.email if u else "",
            "link": f"{base}/go/{demo.magic_link(db, u, 'invite', days=7)}" if u else "",
            "widget": f'<script src="{base}/widget.js" data-key="{c.chat_key}" async></script>'}


@router.get("/companies/{company_id}/usage", dependencies=[Depends(key_ok)])
def usage(company_id: int, days: int = 7, since: str = "", db: Session = Depends(db_session)) -> dict:
    """What the assistant did for the business since a moment (the pilot's start) or in the last days: the real
    numbers for the pilot email. The sample data a demo starts with is older than the pilot, so it is not counted."""
    from datetime import datetime, timedelta, timezone

    from ..models import Appointment, Call, Contact, Conversation, Message

    c = _ours(db, company_id)
    start = datetime.now(timezone.utc) - timedelta(days=max(1, min(days, 90)))
    if since:
        try:
            start = datetime.fromisoformat(since.replace("Z", "+00:00"))
            start = start if start.tzinfo else start.replace(tzinfo=timezone.utc)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="since must be an ISO time.") from exc
    since = start
    calls = db.scalar(select(func.count(Call.id)).where(Call.company_id == c.id, Call.created_at >= since)) or 0
    seconds = db.scalar(select(func.coalesce(func.sum(Call.duration_sec), 0)).where(Call.company_id == c.id, Call.created_at >= since)) or 0
    chats = db.scalar(select(func.count(Conversation.id)).where(Conversation.company_id == c.id, Conversation.created_at >= since)) or 0
    convs = select(Conversation.id).where(Conversation.company_id == c.id)
    replies = db.scalar(select(func.count(Message.id)).where(Message.conversation_id.in_(convs), Message.role == "ai", Message.created_at >= since)) or 0
    leads = db.scalar(select(func.count(Contact.id)).where(Contact.company_id == c.id, Contact.created_at >= since)) or 0
    bookings = db.scalar(select(func.count(Appointment.id)).where(Appointment.company_id == c.id, Appointment.created_at >= since)) or 0
    return {"ok": True, "days": days, "calls": calls, "call_minutes": -(-int(seconds) // 60), "chats": chats, "ai_replies": replies,
            "leads": leads, "bookings": bookings, "plan": plans.plan_key(c), "paid_until": c.paid_until.isoformat() if c.paid_until else None}
