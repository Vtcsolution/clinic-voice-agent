"""The platform admin (you): every company, ready demos for prospects, and the voice agents."""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import demo, keys, panels, plans, reports, voice
from ..config import settings
from ..deps import AS_COMPANY, Me, db_session, no_cross_site, platform_admin
from ..models import Call, Company, Contact, Conversation, MagicLink, Prospect, User
from ..niches import NICHES
from .desk import iso

router = APIRouter(prefix="/admin", dependencies=[Depends(no_cross_site)])


@router.get("/companies")
def companies(me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    rows = list(db.scalars(select(Company).order_by(Company.id.desc())))
    count = lambda model: dict(db.execute(select(model.company_id, func.count()).group_by(model.company_id)).all())  # noqa: E731
    contacts, calls, chats = count(Contact), count(Call), count(Conversation)
    owners = {}
    for u in db.scalars(select(User).where(User.role == "owner").order_by(User.id)):
        owners.setdefault(u.company_id, u)
    opened = {}
    for link, uid in db.execute(select(MagicLink, MagicLink.user_id).where(MagicLink.purpose == "demo")):
        opened[uid] = max(opened.get(uid, 0), link.opened)
    return {
        "niches": [{"key": n.key, "label": n.label} for n in NICHES.values()],
        "panels": panels.listing(),
        "plans": [{"key": k, "label": plans.PLANS[k]["label"], "price": plans.PLANS[k]["price"]} for k in ("trial", *plans.PAID)],
        "companies": [{
            "id": c.id, "name": c.name, "slug": c.slug, "niche": NICHES[c.niche].label if c.niche in NICHES else c.niche, "city": c.city,
            "is_demo": c.is_demo, "active": c.active, "plan": plans.plan_key(c), "plan_set": c.plan,
            "paid_until": c.paid_until.isoformat() if c.paid_until else None, "prospect_email": c.prospect_email, "created_at": iso(c.created_at),
            "owner": owners[c.id].email if c.id in owners else "", "demo_opened": opened.get(owners[c.id].id, 0) if c.id in owners else 0,
            "contacts": contacts.get(c.id, 0), "calls": calls.get(c.id, 0), "chats": chats.get(c.id, 0),
            "page": f"{settings().public_base_url}/c/{c.slug}",
            "brief": c.brief or "", "panels": panels.clean(c.panels), "agent_name": c.agent_name,
        } for c in rows],
    }


class CompanyIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    niche: str
    city: str = Field(default="Dubai", max_length=80)
    phone: str = Field(default="", max_length=40)
    email: str = Field(default="", max_length=200)
    website: str = Field(default="", max_length=300)
    agent_name: str = Field(default="Sara", max_length=60)
    owner_email: str = Field(default="", max_length=200)
    owner_name: str = Field(default="", max_length=120)
    demo: bool = True
    read_site: bool = False
    brief: str = Field(default="", max_length=6000)
    panels: list[str] = Field(default_factory=list, max_length=10)


@router.post("/companies")
def add_company(body: CompanyIn, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    """A demo fills itself with sample data and gives a one-click link to send the prospect."""
    if body.niche not in NICHES:
        raise HTTPException(status_code=422, detail="Pick a niche.")
    email = body.owner_email.strip().lower()
    if email and db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(status_code=409, detail="That email already has an account.")
    c = demo.create_company(db, name=body.name, niche_key=body.niche, city=body.city, phone=body.phone, email=body.email,
                            website=body.website, agent_name=body.agent_name, is_demo=body.demo, prospect_email=email)
    c.brief, c.panels = body.brief.strip(), panels.clean(body.panels)
    if body.demo:
        demo.seed(db, c)
    read = None
    if body.read_site and body.website.strip():
        from .. import site_import

        try:
            with db.begin_nested():
                read = site_import.read_into(db, c, body.website.strip())
        except Exception as exc:  # noqa: BLE001  the demo is still made, with sample data
            read = {"error": str(exc)[:200]}
    login = email or f"demo-{c.slug}@{c.slug}.demo"
    u = demo.add_user(db, c, login, body.owner_name or "Owner", "owner")
    token = demo.magic_link(db, u, "demo" if body.demo else "invite", days=demo.DEMO_DAYS if body.demo else 7)
    base = settings().public_base_url
    return {"ok": True, "id": c.id, "link": f"{base}/go/{token}", "page": f"{base}/c/{c.slug}", "site": read}


@router.post("/companies/{company_id}/link")
def new_link(company_id: int, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    c = db.get(Company, company_id)
    u = db.scalar(select(User).where(User.company_id == company_id, User.role == "owner").order_by(User.id)) if c else None
    if u is None:
        raise HTTPException(status_code=404, detail="That company has no owner login.")
    token = demo.magic_link(db, u, "demo" if c.is_demo else "invite", days=demo.DEMO_DAYS if c.is_demo else 7)
    return {"ok": True, "link": f"{settings().public_base_url}/go/{token}"}


class TrainIn(BaseModel):
    brief: str = Field(default="", max_length=6000)
    panels: list[str] = Field(default_factory=list, max_length=10)
    agent_name: str = Field(default="", max_length=60)


@router.put("/companies/{company_id}/train")
def train(company_id: int, body: TrainIn, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    """Change what the agents know about this business and which parts it sees. Works at once: the chat reads
    it on the next message and a call reads it when it starts."""
    c = db.get(Company, company_id)
    if c is None:
        raise HTTPException(status_code=404, detail="No such company.")
    c.brief, c.panels = body.brief.strip(), panels.clean(body.panels)
    if body.agent_name.strip():
        c.agent_name = body.agent_name.strip()[:60]
    return {"ok": True, "panels": panels.clean(c.panels)}


class ActiveIn(BaseModel):
    active: bool


@router.post("/companies/{company_id}/active")
def set_active(company_id: int, body: ActiveIn, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    c = db.get(Company, company_id)
    if c is None:
        raise HTTPException(status_code=404, detail="Not found.")
    c.active = body.active
    return {"ok": True}


@router.post("/companies/{company_id}/real")
def make_real(company_id: int, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    """The prospect signed: the demo becomes their real workspace (sample data stays until they delete it)."""
    c = db.get(Company, company_id)
    if c is None:
        raise HTTPException(status_code=404, detail="Not found.")
    c.is_demo = False
    return {"ok": True}


class PlanIn(BaseModel):
    plan: str
    paid_until: str = ""


@router.post("/companies/{company_id}/plan")
def set_plan(company_id: int, body: PlanIn, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    """After they pay: the plan and the day it is paid until."""
    from datetime import date

    c = db.get(Company, company_id)
    if c is None:
        raise HTTPException(status_code=404, detail="Not found.")
    if body.plan not in ("trial", *plans.PAID):
        raise HTTPException(status_code=422, detail="Unknown plan.")
    try:
        until = date.fromisoformat(body.paid_until) if body.paid_until else None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="The date must look like 2027-01-31.") from exc
    c.plan, c.paid_until = body.plan, until
    if body.plan in plans.PAID:
        c.is_demo = False
    return {"ok": True}


@router.delete("/companies/{company_id}")
def delete_company(company_id: int, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    c = db.get(Company, company_id)
    if c is None:
        raise HTTPException(status_code=404, detail="Not found.")
    if not c.is_demo:
        raise HTTPException(status_code=409, detail="Only demos can be deleted here. Switch a real company off instead.")
    db.delete(c)
    return {"ok": True}


@router.post("/companies/{company_id}/open")
def open_company(company_id: int, response: Response, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    if db.get(Company, company_id) is None:
        raise HTTPException(status_code=404, detail="Not found.")
    response.set_cookie(AS_COMPANY, str(company_id), httponly=True, samesite="lax", path="/",
                        secure=settings().public_base_url.startswith("https://"))
    return {"ok": True, "go": "/app"}


@router.post("/close")
def close_company(response: Response, me: Me = Depends(platform_admin)) -> dict:
    response.delete_cookie(AS_COMPANY, path="/")
    return {"ok": True}


@router.get("/platform")
def platform(me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    """What is connected. Only yes/no: keys never leave the server."""
    s = settings()
    return {
        "keys": [
            {"name": "Voice platform key", "on": bool(s.retell_api_key)},
            {"name": "Voice platform public key", "on": bool(s.retell_public_key)},
            {"name": "Phone number for AI calls", "on": bool(s.voice_from_number)},
            {"name": "Chat AI key", "on": bool(s.anthropic_api_key)},
            {"name": "WhatsApp app secret", "on": bool(s.wa_app_secret)},
            {"name": "WhatsApp verify token", "on": bool(s.wa_verify_token)},
            {"name": "Email sending (weekly reports)", "on": reports.mail_ready()},
            {"name": "Payment links for plans", "on": any(s.pay_links.values())},
            {"name": "Trademark records account (free name check)", "on": _tm_ready(db)},
        ],
        "connections": keys.listing() + [{
            "key": "trademark", "name": "Trademark records (free name check)", "on": _tm_ready(db), "typed_here": False,
            "what": "The free brand name check page looks names up in trademark records.",
            "where": "Make a free account at markerapi.com (1,000 checks a month) and type its username and password.",
            "fields": [{"name": "username", "label": "Username", "secret": True, "needed": True, "set": _tm_ready(db), "value": ""},
                       {"name": "password", "label": "Password", "secret": True, "needed": True, "set": _tm_ready(db), "value": ""}]}],
        "voice_agents": [{"niche": n.label, "agent_id": voice.stored(db, voice.agent_key(n.key))} for n in NICHES.values()],
        "voice_auto": {"at": voice.stored(db, "voice_auto_at"), "error": voice.stored(db, "voice_auto_error")},
        "chat_model": s.chat_model, "voice_languages": s.voice_languages, "public_base_url": s.public_base_url,
        "whatsapp_webhook": f"{s.public_base_url}/whatsapp/webhook", "meta_webhook": f"{s.public_base_url}/meta/webhook",
        "demo_page": f"{s.public_base_url}/demo",
    }


def _tm_ready(db: Session) -> bool:
    from .. import trademark

    return trademark.ready(db)


class ConnectionIn(BaseModel):
    values: dict[str, str] = Field(default_factory=dict)


@router.put("/connections/{key}")
def save_connection(key: str, body: ConnectionIn, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    """Keys typed into the panel. Kept encrypted, never shown back. An empty field keeps what was there."""
    values = {k: str(v)[:600] for k, v in body.values.items()}
    if key == "trademark":
        from .. import trademark

        if not (values.get("username", "").strip() and values.get("password", "").strip()):
            raise HTTPException(422, "Type the username and the password.")
        trademark.set_account(db, values["username"], values["password"])
        return {"ok": True, "on": True}
    if not keys.group(key):
        raise HTTPException(404, "No such connection.")
    port = values.get("SMTP_PORT", "").strip()
    if port and not port.isdigit():
        raise HTTPException(422, "The port is a number, usually 465.")
    keys.save(db, key, values)
    return {"ok": True, "on": next(g["on"] for g in keys.listing() if g["key"] == key)}


@router.delete("/connections/{key}")
def clear_connection(key: str, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    if not keys.group(key):
        raise HTTPException(404, "No such connection.")
    keys.clear(db, key)
    return {"ok": True}


@router.get("/records")
def records(days: int = 30, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    """The admin's dashboard: demos, who opened them and from where, what was sent, and usage by day."""
    from .. import visits

    return visits.dashboard(db, days)


@router.get("/start")
def start(me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    """The Start here page: what is done and what is next."""
    s = settings()
    count = lambda model, *where: db.scalar(select(func.count()).select_from(model).where(*where)) or 0  # noqa: E731
    agents = [bool(voice.stored(db, voice.agent_key(n.key))) for n in NICHES.values()]
    return {"steps": [
        {"key": "chat", "done": bool(s.anthropic_api_key)},
        {"key": "voice", "done": bool(s.retell_api_key and s.retell_public_key)},
        {"key": "agents", "done": all(agents)},
        {"key": "demo", "done": count(Company) > 0},
        {"key": "talk", "done": count(Call) + count(Conversation) > 0},
        {"key": "email", "done": reports.mail_ready()},
        {"key": "find", "done": count(Prospect) > 0},
        {"key": "pitch", "done": count(Prospect, Prospect.emailed_at.is_not(None)) > 0},
    ]}


class RecordsIn(BaseModel):
    username: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=2, max_length=200)


@router.put("/keys/trademark")
def save_trademark_account(body: RecordsIn, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    """The trademark records account behind the free name check. Kept encrypted, never shown back."""
    from .. import trademark

    trademark.set_account(db, body.username, body.password)
    return {"ok": True}


@router.post("/voice/setup")
def setup_voice(me: Me = Depends(platform_admin)) -> dict:
    try:
        return {"ok": True, "done": voice.setup_agents()}
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

