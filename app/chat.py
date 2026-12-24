"""The AI chat agent: answers on the website chat and on WhatsApp with the same
tools as the call agent (search, book, move, cancel, save the lead, call back).

A person can take over a conversation at any time (ai_on = False): the agent then
stays quiet until it is handed back.
"""

import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import crm, plans, prompts, schedule
from .config import settings
from . import llm
from .models import Company, Contact, Conversation, Message, utcnow
from .niches import niche
from .tools import Ctx, definitions, run

log = logging.getLogger("chat")
HISTORY = 16          # messages the agent reads back (fewer = cheaper)
MAX_STEPS = 6         # tool rounds per customer message
OFFLINE = "Thanks for your message. Our team will reply here shortly."


def conversation(db: Session, company: Company, channel: str, external_id: str, name: str = "") -> Conversation:
    conv = db.scalar(select(Conversation).where(Conversation.company_id == company.id, Conversation.channel == channel,
                                                Conversation.external_id == external_id))
    if conv is None:
        conv = Conversation(company_id=company.id, channel=channel, external_id=external_id, visitor_name=name[:160])
        db.add(conv)
        db.flush()
    elif name and not conv.visitor_name:
        conv.visitor_name = name[:160]
    return conv


def add(db: Session, conv: Conversation, role: str, text: str, external_id: str = "", status: str = "") -> Message:
    m = Message(conversation_id=conv.id, role=role, text=text[:4000], external_id=external_id, status=status)
    db.add(m)
    conv.last_message_at = utcnow()
    if role == "customer":
        conv.last_customer_at = conv.last_message_at
        conv.unread += 1
    db.flush()
    return m


def _history(db: Session, conv: Conversation) -> list[dict]:
    """The conversation as the model reads it: customer = user, everyone else = assistant, turns merged."""
    rows = list(db.scalars(select(Message).where(Message.conversation_id == conv.id, Message.role != "note")
                           .order_by(Message.id.desc()).limit(HISTORY)))[::-1]
    out: list[dict] = []
    for m in rows:
        role = "user" if m.role == "customer" else "assistant"
        text = m.text if m.role != "staff" else f"(A person from the team wrote:) {m.text}"
        if out and out[-1]["role"] == role:
            out[-1]["content"] += "\n" + text
        else:
            out.append({"role": role, "content": text})
    while out and out[0]["role"] != "user":
        out.pop(0)
    return out


def _tools(company: Company) -> list[dict]:
    return [{"name": t["name"], "description": t["description"],
             "input_schema": {"type": "object", "properties": t["properties"], "required": t["required"]}}
            for t in definitions(niche(company.niche))]


def _client():
    import anthropic

    return anthropic.Anthropic(api_key=settings().anthropic_api_key, max_retries=2, timeout=60)


def think(db: Session, company: Company, conv: Conversation, client=None) -> str:  # noqa: ANN001
    """The agent's answer to the conversation so far. Tools run inside; their effects are saved."""
    messages = _history(db, conv)
    if not messages:
        return ""
    known = conv.external_id if conv.channel == "whatsapp" else ""
    clock = schedule.now(company)
    same, changing = prompts.chat_parts(company, conv.channel, f"{clock.strftime('%A %d %B %Y, %H:%M')}", known)
    if conv.contact_id:
        c = db.get(Contact, conv.contact_id)
        if c:
            changing += f"\n## Who this is\nA known {niche(company.niche).contact.lower()}: {c.name or 'no name yet'}, phone +{c.phone}. {c.interest}\n"
    # The tools and the business part are the same for every message, so the model keeps them ready
    # and later messages cost much less. Only the clock and the person are read fresh.
    system = [{"type": "text", "text": same, "cache_control": {"type": "ephemeral"}}, {"type": "text", "text": changing}]
    ctx = Ctx(company=company, channel=conv.channel, known_phone=known)
    mine = llm.own(company) if client is None else None
    if mine and mine["kind"] == "openai":   # their own key with another provider: the same tools, the OpenAI-style way
        words = llm.openai_turns(mine, f"{same}\n{changing}", messages, _tools(company),
                                 lambda name, args: _json(run(db, ctx, name, args)), MAX_STEPS)
        _link(db, company, conv, ctx)
        return words
    if mine:
        import anthropic

        client = anthropic.Anthropic(api_key=mine["key"], max_retries=2, timeout=60)
    client = client or _client()
    model = mine["model"] if mine else settings().chat_model
    words = ""
    for _ in range(MAX_STEPS):
        r = client.messages.create(model=model, max_tokens=600, system=system, tools=_tools(company), messages=messages)
        content, calls = [], []
        for block in r.content:
            if block.type == "text":
                content.append({"type": "text", "text": block.text})
                words = block.text.strip() or words
            elif block.type == "tool_use":
                content.append({"type": "tool_use", "id": block.id, "name": block.name, "input": block.input})
                calls.append(block)
        if r.stop_reason != "tool_use" or not calls:
            break
        messages.append({"role": "assistant", "content": content})
        results = []
        for c in calls:
            out = run(db, ctx, c.name, c.input if isinstance(c.input, dict) else {})
            results.append({"type": "tool_result", "tool_use_id": c.id, "content": _json(out)})
        messages.append({"role": "user", "content": results})
        words = ""
    _link(db, company, conv, ctx)
    return words


def _json(value: dict) -> str:
    import json

    return json.dumps(value, ensure_ascii=False, default=str)


def _link(db: Session, company: Company, conv: Conversation, ctx: Ctx) -> None:
    """The first time a chat reaches a contact, it joins their timeline."""
    if conv.contact_id or not ctx.contact_ids:
        return
    conv.contact_id = max(ctx.contact_ids)
    first = db.scalar(select(Message.text).where(Message.conversation_id == conv.id, Message.role == "customer").order_by(Message.id))
    where = "WhatsApp" if conv.channel == "whatsapp" else "the website chat"
    crm.log(db, company.id, conv.contact_id, "whatsapp" if conv.channel == "whatsapp" else "chat", f"Wrote on {where}: {first or ''}")


def answer(db: Session, company: Company, conv: Conversation, client=None) -> Message | None:  # noqa: ANN001
    """Run the agent for the newest customer message, if the AI is on for this chat. Returns the reply saved."""
    if not (conv.ai_on and company.ai_chat_on):
        return None
    newest = db.scalar(select(Message.role).where(Message.conversation_id == conv.id, Message.role != "note").order_by(Message.id.desc()))
    if newest != "customer":   # already answered (several quick messages get one answer)
        return None
    if company.is_demo and not plans.chats_ok(db, company):
        note = plans.limit_note()
        last_ai = db.scalar(select(Message.text).where(Message.conversation_id == conv.id, Message.role == "ai").order_by(Message.id.desc()))
        return None if last_ai == note else add(db, conv, "ai", note)
    mine = llm.own(company) is not None    # their own AI key: their own account pays, so no reply limit from the plan
    if not mine and ((not settings().anthropic_api_key and client is None) or not plans.chats_ok(db, company)):
        already = db.scalar(select(Message.id).where(Message.conversation_id == conv.id, Message.role == "ai"))
        return None if already else add(db, conv, "ai", OFFLINE)
    try:
        text = think(db, company, conv, client)
    except Exception:  # noqa: BLE001 - a model outage must never lose the customer's message
        log.exception("chat agent failed for conversation %s", conv.id)
        text = ""
    if not text:
        text = "Sorry, I could not answer that just now. A person from our team will reply here shortly."
        conv.ai_on = False   # a person picks it up
    return add(db, conv, "ai", text)


def contact_from_whatsapp(db: Session, company: Company, conv: Conversation, phone: str, name: str) -> None:
    """On WhatsApp we know the number from the first message, so the contact exists at once."""
    if conv.contact_id:
        return
    c = crm.upsert_contact(db, company, name=name, phone=phone, source="whatsapp")
    if not c.lead_status:
        c.lead_status = "follow_up"
    conv.contact_id = c.id


def stamp(dt: datetime | None) -> str:
    if dt is None:
        return ""
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat(timespec="seconds")
