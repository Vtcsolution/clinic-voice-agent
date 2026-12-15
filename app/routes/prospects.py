"""Find businesses (platform admin): search the map sources, read each website, make a demo, send the pitch."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import demo, prospects, reports
from ..config import settings
from ..deps import Me, db_session, no_cross_site, platform_admin
from ..models import Call, Company, Conversation, MagicLink, Prospect, User
from ..niches import NICHES
from .desk import iso

router = APIRouter(prefix="/admin/prospects", dependencies=[Depends(no_cross_site)])
STATUSES = ("new", "demo", "pitched", "replied", "won", "skipped")


def out(p: Prospect, used: dict | None = None) -> dict:
    return {"id": p.id, "name": p.name, "niche": NICHES[p.niche].label if p.niche in NICHES else p.niche, "city": p.city, "phone": p.phone,
            "whatsapp": p.whatsapp, "email": p.email, "website": p.website, "address": p.address, "rating": p.rating, "reviews": p.reviews,
            "source": [prospects.SOURCES.get(s, s) for s in p.source.split(",") if s], "scanned": p.scanned, "has_chat": p.has_chat,
            "has_booking": p.has_booking, "site_note": p.site_note, "status": p.status, "company_id": p.company_id, "emailed_at": iso(p.emailed_at),
            "opens": p.email_opens or 0, "opened_at": iso(p.email_opened_at), "send_at": iso(p.send_at),
            "angle": prospects.angle(p), "created_at": iso(p.created_at), **(used or {})}


@router.get("")
def listing(status: str = "", niche: str = "", q: str = "", page: int = 1, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    where = []
    if status in STATUSES:
        where.append(Prospect.status == status)
    if niche in NICHES:
        where.append(Prospect.niche == niche)
    if q.strip():
        like = f"%{q.strip().lower()}%"
        where.append(or_(func.lower(Prospect.name).like(like), func.lower(Prospect.city).like(like), Prospect.phone.like(like)))
    total = db.scalar(select(func.count()).select_from(Prospect).where(*where)) or 0
    size, page = 50, max(1, page)
    rows = list(db.scalars(select(Prospect).where(*where).order_by(Prospect.id.desc()).limit(size).offset((page - 1) * size)))
    ids = [p.company_id for p in rows if p.company_id]
    used: dict[int, dict] = {}
    if ids:
        calls = dict(db.execute(select(Call.company_id, func.count()).where(Call.company_id.in_(ids), Call.call_id.not_like("demo-%")).group_by(Call.company_id)).all())
        chats = dict(db.execute(select(Conversation.company_id, func.count()).where(Conversation.company_id.in_(ids), Conversation.channel == "web")
                                .group_by(Conversation.company_id)).all())
        opened = dict(db.execute(select(User.company_id, func.max(MagicLink.opened)).join(MagicLink, MagicLink.user_id == User.id)
                                 .where(User.company_id.in_(ids)).group_by(User.company_id)).all())
        used = {i: {"opened": opened.get(i) or 0, "calls": calls.get(i, 0), "chats": chats.get(i, 0)} for i in ids}
    counts = dict(db.execute(select(Prospect.status, func.count()).group_by(Prospect.status)).all())
    return {"prospects": [out(p, used.get(p.company_id or 0)) for p in rows], "total": total, "page": page, "pages": max(1, -(-total // size)),
            "counts": {s: counts.get(s, 0) for s in STATUSES}, "sources": prospects.ready(db), "mail": reports.mail_ready(),
            "niches": [{"key": k, "label": NICHES[k].label} for k in prospects.LOOK if k in NICHES]}


class SearchIn(BaseModel):
    niche: str
    place: str = Field(min_length=2, max_length=80)
    source: str = "all"
    radius_km: int = Field(default=10, ge=1, le=50)
    country: str = Field(default="AE", min_length=2, max_length=2)


@router.post("/search")
def search(body: SearchIn, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    try:
        return {"ok": True, **prospects.search(db, niche_key=body.niche, place=body.place, source=body.source, radius_km=body.radius_km,
                                               country=body.country.upper())}
    except prospects.SourceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


class KeysIn(BaseModel):
    google: str = Field(default="", max_length=300)
    tomtom: str = Field(default="", max_length=300)
    geoapify: str = Field(default="", max_length=300)


@router.put("/keys")
def save_keys(body: KeysIn, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    """A key that is typed replaces the saved one; an empty box keeps it. Keys are never shown back."""
    for source, value in body.model_dump().items():
        if value.strip():
            prospects.set_key(db, source, value)
    db.flush()
    return {"ok": True, "sources": prospects.ready(db)}


@router.delete("/keys/{source}")
def remove_key(source: str, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    if source not in prospects.KEYED:
        raise HTTPException(status_code=404, detail="Unknown source.")
    prospects.set_key(db, source, "")
    return {"ok": True}


def _one(db: Session, prospect_id: int) -> Prospect:
    p = db.get(Prospect, prospect_id)
    if p is None:
        raise HTTPException(status_code=404, detail="Not found.")
    return p


class ScanIn(BaseModel):
    limit: int = Field(default=15, ge=1, le=40)


@router.post("/scan")
def scan_new(body: ScanIn, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    """Read the websites of the newest businesses not read yet, a few at a time."""
    rows = list(db.scalars(select(Prospect).where(Prospect.scanned.is_(False)).order_by(Prospect.id.desc()).limit(body.limit)))
    for p in rows:
        prospects.scan(p)
    left = db.scalar(select(func.count()).select_from(Prospect).where(Prospect.scanned.is_(False))) or 0
    return {"ok": True, "read": len(rows), "left": max(0, left - len(rows))}


@router.post("/{prospect_id}/scan")
def scan_one(prospect_id: int, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    p = _one(db, prospect_id)
    prospects.scan(p)
    return {"ok": True, "prospect": out(p)}


@router.post("/{prospect_id}/demo")
def make_demo(prospect_id: int, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    """Their own demo, filled from their website when it can be read. Then the message to send."""
    p = _one(db, prospect_id)
    read = None
    if not p.company_id or db.get(Company, p.company_id) is None:
        if not p.scanned:
            prospects.scan(p)
        c = demo.create_company(db, name=p.name, niche_key=p.niche, city=p.city, phone=p.phone, email=p.email, website=p.website, is_demo=True,
                                prospect_email=p.email)
        demo.seed(db, c)
        if p.website and settings().anthropic_api_key:
            from .. import site_import

            try:
                with db.begin_nested():
                    read = site_import.read_into(db, c, p.website)
            except Exception as exc:  # noqa: BLE001  the demo keeps its sample data
                read = {"error": str(exc)[:160]}
        u = demo.add_user(db, c, f"demo-{c.slug}@{c.slug}.demo", "Owner", "owner")
        token = demo.magic_link(db, u, "demo", days=demo.DEMO_DAYS)
        p.company_id, p.demo_link = c.id, f"{settings().public_base_url}/go/{token}"
        if p.status == "new":
            p.status = "demo"
    c = db.get(Company, p.company_id)
    page = f"{settings().public_base_url}/c/{c.slug}"
    return {"ok": True, "prospect": out(p), "page": page, "link": p.demo_link, "site": read, **prospects.pitch(p, page, p.demo_link)}


@router.get("/{prospect_id}/pitch")
def get_pitch(prospect_id: int, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    p = _one(db, prospect_id)
    c = db.get(Company, p.company_id) if p.company_id else None
    page = f"{settings().public_base_url}/c/{c.slug}" if c else ""
    return {"prospect": out(p), "page": page, "link": p.demo_link if c else "", "mail": reports.mail_ready(), **prospects.pitch(p, page, p.demo_link if c else "")}


class EmailIn(BaseModel):
    text: str = Field(default="", max_length=4000)
    subject: str = Field(default="", max_length=200)
    when: str = Field(default="now", max_length=8)   # now | best | cancel


@router.post("/{prospect_id}/email")
def send_email(prospect_id: int, body: EmailIn, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    p = _one(db, prospect_id)
    if not p.email:
        raise HTTPException(status_code=409, detail="No email is known for this business. Use WhatsApp or the phone.")
    if p.emailed_at:
        raise HTTPException(status_code=409, detail="This business was already emailed. One email each.")
    if body.when == "cancel":
        p.send_at, p.queued_html = None, ""
        return {"ok": True, "send_at": None}
    if not reports.mail_ready():
        raise HTTPException(status_code=409, detail="Email sending is not set up on the server (SMTP in .env).")
    c = db.get(Company, p.company_id) if p.company_id else None
    page = f"{settings().public_base_url}/c/{c.slug}" if c else ""
    made = prospects.pitch(p, page, p.demo_link if c else "")
    html = made["html"] if not body.text.strip() else "".join(
        f"<p style=\"font:15px/1.6 Arial,sans-serif;color:#12262b;margin:0 0 14px\">{prospects._esc(x)}</p>" for x in body.text.split("\n\n") if x.strip())
    html, subject = prospects.tracked(html, p), body.subject.strip() or made["subject"]
    if body.when == "best":
        p.send_at, p.queued_subject, p.queued_html = prospects.best_time(), subject[:200], html
        return {"ok": True, "send_at": iso(p.send_at)}
    p.send_at = None
    try:
        reports.send_mail([p.email], subject, html)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"The email was not sent: {str(exc)[:120]}") from exc
    p.emailed_at = datetime.now(timezone.utc)
    if p.status in {"new", "demo"}:
        p.status = "pitched"
    return {"ok": True}


class StatusIn(BaseModel):
    status: str


@router.post("/{prospect_id}/status")
def set_status(prospect_id: int, body: StatusIn, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    if body.status not in STATUSES:
        raise HTTPException(status_code=422, detail="Unknown step.")
    _one(db, prospect_id).status = body.status
    return {"ok": True}


@router.delete("/{prospect_id}")
def remove(prospect_id: int, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    """Skipped, not deleted: a business you removed must not come back in the next search."""
    _one(db, prospect_id).status = "skipped"
    return {"ok": True}
