"""Signing in and out, one-click links, and changing the password."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import panels
from ..config import settings
from ..deps import AS_COMPANY, COOKIE, Limiter, Me, client_ip, current, db_session, no_cross_site
from ..models import Company, LoginSession, MagicLink, User
from ..niches import niche
from ..security import SESSION_DAYS, aware, check_password, hash_password, new_token, session_expiry, token_id

router = APIRouter(dependencies=[Depends(no_cross_site)])
tries = Limiter(10, 15 * 60)


def start_session(db: Session, response: Response, user: User) -> None:
    token = new_token()
    db.add(LoginSession(id=token_id(token), user_id=user.id, expires_at=session_expiry()))
    user.last_login_at = datetime.now(timezone.utc)
    secure = settings().public_base_url.startswith("https://")
    response.set_cookie(COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True, samesite="lax", secure=secure, path="/")


class LoginIn(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(db_session)) -> dict:
    email = body.email.strip().lower()
    if not tries.ok(f"{client_ip(request)}|{email}"):
        raise HTTPException(status_code=429, detail="Too many tries. Wait 15 minutes and try again.")
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not user.active or not user.password_hash or not check_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Wrong email or password.")
    start_session(db, response, user)
    if user.company_id:
        from .. import trail

        trail.note(db, db.get(Company, user.company_id), "signin", "Signed in with the email and password", request)
    return {"ok": True, "go": "/app"}


@router.post("/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(db_session)) -> dict:
    token = request.cookies.get(COOKIE)
    if token:
        row = db.get(LoginSession, token_id(token))
        if row:
            db.delete(row)
    response.delete_cookie(COOKIE, path="/")
    response.delete_cookie(AS_COMPANY, path="/")
    return {"ok": True}


@router.get("/go/{token}")
def magic(token: str, request: Request, db: Session = Depends(db_session)):
    """A demo link or an invite: signs the person in and opens their dashboard."""
    link = db.get(MagicLink, token_id(token))
    if link is None or aware(link.expires_at) < datetime.now(timezone.utc):
        return RedirectResponse("/login?expired=1", status_code=303)
    user = db.get(User, link.user_id)
    if user is None or not user.active:
        return RedirectResponse("/login?expired=1", status_code=303)
    link.opened += 1
    link.last_opened_at = datetime.now(timezone.utc)
    from .. import trail, visits

    if link.purpose == "demo" and user.company_id and not request.cookies.get(trail.LOOK):
        visits.record(db, request, db.get(Company, user.company_id), "dashboard")
        trail.note(db, db.get(Company, user.company_id), "signin", "Opened the demo with the one-click link", request)
    page = RedirectResponse("/app#welcome" if link.opened == 1 and link.purpose != "look" else "/app", status_code=303)
    if link.purpose == "look":       # our own team looking at a demo: this browser is not counted as the business
        trail.mark_ours(page)
    start_session(db, page, user)
    return page


@router.get("/auth/me")
def me(who: Me = Depends(current), db: Session = Depends(db_session)) -> dict:
    from .. import clients

    c = who.company
    n = niche(c.niche) if c else None
    return {
        "theme": (c.theme or {}) if c else {},
        "bill": clients.bill_note(c) if c else None,
        "updates": [u for u in clients.updates_for(db, c) if not u["seen"]][:3] if c else [],
        "needs_connect": bool(c and not c.is_demo and not any(s["connected"] for s in clients.connect_state(db, c)["sources"])),
        "whatsapp": settings().contact_whatsapp,
        "user": {"id": who.user.id, "name": who.user.name, "email": who.user.email, "role": who.user.role,
                 "has_password": bool(who.user.password_hash)},
        "company": None if c is None else {
            "id": c.id, "name": c.name, "slug": c.slug, "niche": c.niche, "niche_label": n.label, "name_check": n.name_check, "is_demo": c.is_demo,
            "currency": c.currency, "timezone": c.timezone, "agent_name": c.agent_name, "hidden_pages": panels.hidden_pages(c),
            "words": {"contact": n.contact, "contacts": n.contacts, "booking": n.booking, "bookings": n.bookings,
                      "item": n.item, "items": n.items, "resource": n.resource, "resources": n.resources},
            "stages": c.stages or n.stages, "contact_fields": n.contact_fields, "item_fields": n.item_fields,
        },
        "brand": settings().brand,
    }


class PasswordIn(BaseModel):
    current: str = Field(default="", max_length=200)
    new: str = Field(min_length=8, max_length=200)


@router.post("/auth/password")
def set_password(body: PasswordIn, who: Me = Depends(current), db: Session = Depends(db_session)) -> dict:
    user = db.get(User, who.user.id)
    if user.password_hash and not check_password(body.current, user.password_hash):
        raise HTTPException(status_code=400, detail="The current password is wrong.")
    user.password_hash = hash_password(body.new)
    return {"ok": True}
