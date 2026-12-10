"""Pages anyone can open: the landing page, sign-in, each business's page (talk to
its call agent, chat with its chat agent), and the website chat bubble's endpoints."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import chat, voice
from ..config import settings
from ..deps import COOKIE, Limiter, client_ip, db_session
from ..models import Company, Conversation, Message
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
    return page("app.html")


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
    return {"brand": s.brand, "contact_email": s.contact_email,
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
            "booking": n.booking, "item": n.item, "demo_lines": n.demo_lines, "is_demo": c.is_demo, "chat_key": c.chat_key,
            "voice": voice.web_call_config(db, c), "brand": settings().brand}


# ------------------------------------------------------------------ the chat bubble

def _by_key(db: Session, key: str) -> Company:
    c = db.scalar(select(Company).where(Company.chat_key == key, Company.active.is_(True)))
    if c is None:
        raise HTTPException(status_code=404, detail="Not found.")
    return c


class StartIn(BaseModel):
    visitor: str = Field(default="", max_length=80)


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
    chat.answer(db, c, conv)
    return {"messages": _messages(db, c, body.visitor, body.after), "ai_on": conv.ai_on}


@router.get("/chat/{key}/messages")
def chat_poll(key: str, visitor: str, after: int = 0, db: Session = Depends(db_session)) -> dict:
    """New messages, e.g. a person from the team answering."""
    c = _by_key(db, key)
    if len(visitor) < 30:
        raise HTTPException(status_code=404, detail="Not found.")
    return {"messages": _messages(db, c, visitor, after)}
