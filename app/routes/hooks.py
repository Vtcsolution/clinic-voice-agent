"""What outside services call: the voice platform during and after a call, and WhatsApp."""

import json
import logging

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from sqlalchemy import select

from pydantic import BaseModel, Field

from .. import automation, channels, chat, crm, leads, voice, whatsapp
from ..config import settings
from ..db import session
from ..deps import Limiter, client_ip
from ..models import Company, Contact, Conversation, Message
from ..retell import verified
from ..tools import run

router = APIRouter()
log = logging.getLogger("hooks")


async def from_voice_platform(request: Request) -> dict:
    """The JSON of a request, only if the voice platform signed it with our key."""
    raw = (await request.body()).decode("utf-8")
    if not verified(raw, settings().retell_api_key, request.headers.get("x-retell-signature")):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        return json.loads(raw or "{}")
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="Bad JSON") from exc


@router.post("/voice/tools/{name}")
async def voice_tool(name: str, request: Request) -> JSONResponse:
    body = await from_voice_platform(request)
    call = body.get("call") if isinstance(body.get("call"), dict) else {}
    args = body.get("args") if isinstance(body.get("args"), dict) else {}
    with session() as db:
        company = voice.company_of_call(db, call)
        if company is None:
            return JSONResponse({"ok": False, "problem": "This call is not linked to a business. Take a message and say the team will call back."})
        return JSONResponse(run(db, voice.tool_ctx(company, call), name, args))


@router.post("/voice/webhook")
async def voice_webhook(request: Request) -> Response:
    body = await from_voice_platform(request)
    event, call = body.get("event"), body.get("call") or {}
    if not call.get("call_id") or event not in {"call_started", "call_ended", "call_analyzed"}:
        return Response(status_code=204)
    with session() as db:
        company = voice.company_of_call(db, call)
        if company is not None:
            voice.record(db, company, event, call)
    return Response(status_code=204)


@router.get("/whatsapp/webhook")
@router.get("/meta/webhook")
def meta_verify(request: Request) -> Response:
    q = request.query_params
    token = settings().wa_verify_token
    if q.get("hub.mode") == "subscribe" and token and q.get("hub.verify_token") == token:
        return PlainTextResponse(q.get("hub.challenge", ""))
    return Response(status_code=403)


@router.post("/whatsapp/webhook")
@router.post("/meta/webhook")
async def meta_in(request: Request, later: BackgroundTasks) -> Response:
    """WhatsApp messages, Messenger and Instagram messages, and filled-in lead forms: all signed by Meta."""
    raw = await request.body()
    if not whatsapp.signature_ok(raw, request.headers.get("x-hub-signature-256")):
        return Response(status_code=401)
    try:
        payload = json.loads(raw or b"{}")
    except json.JSONDecodeError:
        return Response(status_code=400)
    if payload.get("object") in {"page", "instagram"}:
        messages, forms = channels.page_events(payload)
        for f in forms:
            later.add_task(read_lead_form, f)
    else:
        messages = [{**m, "channel": "whatsapp", "account": m["phone_number_id"]} for m in whatsapp.incoming(payload)]
    for m in messages:
        conv_id = store_message(m)
        if conv_id:
            later.add_task(reply, conv_id)
    return Response(status_code=200)   # answer at once: Meta sends again if we are slow


def _company_for(db, channel: str, account: str) -> Company | None:  # noqa: ANN001
    column = {"whatsapp": Company.wa_phone_number_id, "messenger": Company.fb_page_id, "instagram": Company.ig_account_id}[channel]
    return db.scalar(select(Company).where(column == account, Company.active.is_(True))) if account else None


def store_message(m: dict) -> int | None:
    """Save the message (once, even if Meta sends it twice). Returns the conversation to answer."""
    with session() as db:
        company = _company_for(db, m["channel"], m["account"])
        if company is None:
            return None
        if m["id"] and db.scalar(select(Message.id).where(Message.external_id == m["id"])):
            return None
        conv = chat.conversation(db, company, m["channel"], m["from"], m.get("name", ""))
        if m["channel"] == "whatsapp":
            first_time = conv.contact_id is None
            chat.contact_from_whatsapp(db, company, conv, m["from"], m.get("name", ""))
            contact = db.get(Contact, conv.contact_id)
            if m.get("ad_id") and contact and not contact.ad_id:
                contact.ad_id, contact.ad_name = m["ad_id"], (m.get("ad_name") or "WhatsApp ad")[:200]
                if first_time:
                    contact.source = "ad"
                crm.log(db, company.id, contact.id, "note", f"Came from the ad: {contact.ad_name}")
            if first_time and contact:
                automation.start_followups(company, contact)
        chat.add(db, conv, "customer", m["text"] or "[empty message]", external_id=m["id"])
        automation.customer_spoke(company, db.get(Contact, conv.contact_id) if conv.contact_id else None)
        if m["kind"] not in {"text", "button", "interactive"}:
            chat.add(db, conv, "note", f"They sent a {m['kind'] or 'message'} the AI cannot read. Reply yourself if needed.")
        return conv.id


def reply(conv_id: int) -> None:
    with session() as db:
        conv = db.get(Conversation, conv_id)
        company = db.get(Company, conv.company_id) if conv else None
        if conv is not None and company is not None:
            automation.respond(db, company, conv)


def read_lead_form(f: dict) -> None:
    with session() as db:
        company = db.scalar(select(Company).where(Company.fb_page_id == f["page_id"], Company.active.is_(True)))
        if company is not None and company.fb_page_token:
            leads.from_meta_form(db, company, f["leadgen_id"], f["ad_id"])


# ------------------------------------------------------------------ leads from a website form, Zapier, or any other tool

class LeadIn(BaseModel):
    name: str = Field(default="", max_length=160)
    phone: str = Field(default="", max_length=40)
    email: str = Field(default="", max_length=200)
    message: str = Field(default="", max_length=1000)
    source: str = Field(default="", max_length=60)      # e.g. "Website form", "Google ad"
    ad: str = Field(default="", max_length=200)
    campaign: str = Field(default="", max_length=200)
    website: str = Field(default="", max_length=10)     # a trap: people leave it empty, robots fill it
    page: str = Field(default="", max_length=300)       # the page of their website the form was on (the chat code sends it)


lead_limit = Limiter(20, 10 * 60)


@router.post("/leads/{key}")
def lead_in(key: str, body: LeadIn, request: Request, later: BackgroundTasks) -> dict:
    """POST a lead as JSON to this address (shown in Settings) and it is answered within a minute."""
    if body.website or not lead_limit.ok(client_ip(request)):
        return {"ok": True}
    with session() as db:
        company = db.scalar(select(Company).where(Company.chat_key == key, Company.active.is_(True)))
        if company is None:
            raise HTTPException(status_code=404, detail="Not found.")
        if not (body.phone.strip() or body.email.strip()):
            raise HTTPException(status_code=422, detail="A phone number or an email is needed.")
        if body.page:
            from datetime import datetime, timezone

            company.site_seen_at = datetime.now(timezone.utc)   # the code on their website sent it: connected
        leads.take(db, company, name=body.name, phone=body.phone, email_addr=body.email, message=body.message,
                   origin=(body.source or "the website form") + (f" ({body.page[:120]})" if body.page else ""),
                   source="ad" if body.ad or body.campaign else "form",
                   ad_name=body.ad, campaign=body.campaign)
    return {"ok": True}
