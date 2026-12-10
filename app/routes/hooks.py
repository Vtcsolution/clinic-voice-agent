"""What outside services call: the voice platform during and after a call, and WhatsApp."""

import json
import logging

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from sqlalchemy import select

from .. import chat, voice, whatsapp
from ..config import settings
from ..db import session
from ..models import Company, Message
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
def whatsapp_verify(request: Request) -> Response:
    q = request.query_params
    token = settings().wa_verify_token
    if q.get("hub.mode") == "subscribe" and token and q.get("hub.verify_token") == token:
        return PlainTextResponse(q.get("hub.challenge", ""))
    return Response(status_code=403)


@router.post("/whatsapp/webhook")
async def whatsapp_in(request: Request, later: BackgroundTasks) -> Response:
    raw = await request.body()
    if not whatsapp.signature_ok(raw, request.headers.get("x-hub-signature-256")):
        return Response(status_code=401)
    try:
        payload = json.loads(raw or b"{}")
    except json.JSONDecodeError:
        return Response(status_code=400)
    for m in whatsapp.incoming(payload):
        conv_id = store_whatsapp(m)
        if conv_id:
            later.add_task(reply_whatsapp, conv_id)
    return Response(status_code=200)   # answer at once: Meta sends again if we are slow


def store_whatsapp(m: dict) -> int | None:
    """Save the message (once, even if Meta sends it twice). Returns the conversation to answer."""
    with session() as db:
        company = db.scalar(select(Company).where(Company.wa_phone_number_id == m["phone_number_id"], Company.active.is_(True)))
        if company is None:
            return None
        if m["id"] and db.scalar(select(Message.id).where(Message.external_id == m["id"])):
            return None
        conv = chat.conversation(db, company, "whatsapp", m["from"], m["name"])
        chat.contact_from_whatsapp(db, company, conv, m["from"], m["name"])
        chat.add(db, conv, "customer", m["text"] or "[empty message]", external_id=m["id"])
        if m["kind"] not in {"text", "button", "interactive"}:
            chat.add(db, conv, "note", f"They sent a {m['kind'] or 'message'} the AI cannot read. Reply yourself if needed.")
        return conv.id


def reply_whatsapp(conv_id: int) -> None:
    with session() as db:
        from ..models import Conversation

        conv = db.get(Conversation, conv_id)
        company = db.get(Company, conv.company_id) if conv else None
        if conv is None or company is None:
            return
        msg = chat.answer(db, company, conv)
        if msg is None:
            return
        ok, ext = whatsapp.send_text(company, conv.external_id, msg.text)
        msg.status = "sent" if ok else "failed"
        msg.external_id = ext if ok else ""
        if not ok:
            chat.add(db, conv, "note", f"The reply was not delivered on WhatsApp: {ext}")
