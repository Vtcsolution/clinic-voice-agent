"""The AI call agent: one shared voice agent per niche on the voice platform, the
tools it calls during a call, what it reports after a call, and outbound calls.

    python -m app.voice            make or update the four niche agents
    python -m app.voice --dry-run  only print what would be sent
"""

import json
import sys
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import crm, plans, prompts, schedule
from .config import settings
from .db import session
from .models import Appointment, Call, Company, Contact, Setting
from .niches import NICHES, Niche, niche
from .retell import Platform
from .tools import Ctx, definitions

LEAD_CHOICES = ["hot", "follow_up", "cold"]
CALL_HOURS = (9, 18)   # UAE rules for calls that sell: 9 AM to 6 PM, the business's own time


def agent_key(niche_key: str) -> str:
    return f"voice_agent:{niche_key}"


def llm_key(niche_key: str) -> str:
    return f"voice_llm:{niche_key}"


def stored(db: Session, key: str) -> str:
    row = db.get(Setting, key)
    return row.value if row else ""


def store(db: Session, key: str, value: str) -> None:
    row = db.get(Setting, key)
    if row:
        row.value = value
    else:
        db.add(Setting(key=key, value=value))


def agent_for(db: Session, company: Company) -> str:
    return company.voice_agent_id or stored(db, agent_key(company.niche))


# ------------------------------------------------------------------ what is sent to the platform

def tools(n: Niche) -> list[dict]:
    base = settings().public_base_url
    out = [{"type": "end_call", "name": "end_call", "description": "End the call after the goodbye, when the caller needs nothing else."}]
    for t in definitions(n):
        out.append({
            "type": "custom", "name": t["name"], "description": t["description"], "url": f"{base}/voice/tools/{t['name']}", "method": "POST",
            "parameters": {"type": "object", "properties": t["properties"], "required": t["required"]},
            "speak_during_execution": True, "speak_after_execution": True,
            "execution_message_description": t["waiting"], "timeout_ms": 10000,
        })
    return out


def analysis(n: Niche) -> list[dict]:
    return [
        {"type": "enum", "name": "lead_status", "choices": LEAD_CHOICES, "required": False,
         "description": f"hot: {n.hot}. follow_up: the team must get back to them (unanswered question, asked for a person, unfinished booking, "
                        "interested but not ready). cold: wrong number, spam, sales call to the business, no interest."},
        {"type": "string", "name": "customer_name", "required": False, "description": "The customer's full name, if they gave it."},
        {"type": "string", "name": "customer_phone", "required": False, "description": "The phone number they gave, digits only. Empty if none."},
        {"type": "string", "name": "reason", "required": False, "description": "Why they called or what they want, in under 12 words."},
        {"type": "boolean", "name": "booked", "required": False, "description": f"True if a {n.booking.lower()} was booked or moved in this call."},
        {"type": "string", "name": "next_step", "required": False, "description": "What the team must do next for this customer, in one sentence. Empty if nothing."},
    ]


def llm_body(n: Niche) -> dict:
    return {
        "model_config": {"type": "cascading", "primary": {"model": settings().retell_model}, "temperature": 0},
        "start_speaker": "agent",
        "begin_message": prompts.voice_begin(),
        "general_prompt": prompts.voice_prompt(n),
        "general_tools": tools(n),
    }


def agent_body(n: Niche, llm_id: str, voice_id: str) -> dict:
    s = settings()
    langs = s.voice_languages or ["en-US"]
    return {
        "agent_name": f"{s.brand} {n.label} agent",
        "response_engine": {"type": "retell-llm", "llm_id": llm_id},
        "voice_id": voice_id,
        "language": langs[0] if len(langs) == 1 else langs,
        "timezone": "Asia/Dubai",
        "webhook_url": f"{s.public_base_url}/voice/webhook",
        "webhook_events": ["call_started", "call_ended", "call_analyzed"],
        "post_call_analysis_data": analysis(n),
        "end_call_after_silence_ms": 30000,
        "max_call_duration_ms": 10 * 60 * 1000,   # no call can run up a bill
    }


def pick_voice(voices: list[dict]) -> str:
    def score(v: dict) -> int:
        return ((4 if (v.get("gender") or "").lower() == "female" else 0)
                + (2 if any(a in (v.get("accent") or "").lower() for a in ("british", "american")) else 0)
                + (1 if (v.get("provider") or "").lower() == "retell" else 0))
    if not voices:
        raise RuntimeError("The voice platform returned no voices.")
    return max(voices, key=score)["voice_id"]


def setup_agents() -> list[str]:
    """Make or update the shared agent of every niche. Returns what was done, in words."""
    s = settings()
    if not s.retell_api_key:
        raise RuntimeError("RETELL_API_KEY is empty in .env.")
    if not s.public_base_url.startswith("https://"):
        raise RuntimeError("PUBLIC_BASE_URL must be the real https address of this app: the voice platform calls it during a call.")
    api = Platform(s.retell_api_key)
    done = []
    with session() as db:
        voice = stored(db, "voice_id") or pick_voice(api.voices())
        store(db, "voice_id", voice)
        for n in NICHES.values():
            llm = api.save_llm(stored(db, llm_key(n.key)), llm_body(n))
            agent = api.save_agent(stored(db, agent_key(n.key)), agent_body(n, llm["llm_id"], voice))
            store(db, llm_key(n.key), llm["llm_id"])
            store(db, agent_key(n.key), agent["agent_id"])
            done.append(f"{n.label}: {agent['agent_id']}")
    return done


def signature() -> str:
    """A fingerprint of what the call agents are told and can do. It changes when an update changes them."""
    import hashlib

    parts = [[llm_body(n), agent_body(n, "", "")] for n in NICHES.values()]
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()


def auto_setup() -> str:
    """After an update the call agents get the new words and tools by themselves (no button). Returns what happened."""
    s = settings()
    if not s.retell_api_key or not s.public_base_url.startswith("https://"):
        return "off"
    sig = signature()
    with session() as db:
        have = all(stored(db, agent_key(n.key)) for n in NICHES.values())
        if have and stored(db, "voice_sig") == sig:
            return "same"
    try:
        setup_agents()
    except Exception as exc:  # noqa: BLE001 - tried again next hour; the admin sees why on Connections
        with session() as db:
            store(db, "voice_auto_error", str(exc)[:300])
        return "failed"
    with session() as db:
        store(db, "voice_sig", sig)
        store(db, "voice_auto_error", "")
        store(db, "voice_auto_at", datetime.now(timezone.utc).isoformat())
    return "updated"


# ------------------------------------------------------------------ which company a call belongs to

def company_of_call(db: Session, call: dict) -> Company | None:
    for bag in (call.get("retell_llm_dynamic_variables"), call.get("metadata")):
        if isinstance(bag, dict) and str(bag.get("company_id", "")).isdigit():
            c = db.get(Company, int(bag["company_id"]))
            if c and c.active:
                return c
    agent = call.get("agent_id")
    if agent:
        return db.scalar(select(Company).where(Company.voice_agent_id == agent, Company.active.is_(True)))
    return None


def tool_ctx(company: Company, call: dict) -> Ctx:
    direction = call.get("direction") or ""
    known = call.get("to_number") if direction == "outbound" else call.get("from_number")
    return Ctx(company=company, channel="call", call_id=str(call.get("call_id") or ""), known_phone=crm.phone_norm(known or "", company.country_code))


# ------------------------------------------------------------------ after a call

def _iso(ms) -> datetime | None:  # noqa: ANN001
    return datetime.fromtimestamp(ms / 1000, timezone.utc) if isinstance(ms, (int, float)) else None


def record(db: Session, company: Company, event: str, call: dict) -> None:
    """Store what the platform tells us; a later event never wipes what an earlier one stored."""
    call_id = str(call.get("call_id") or "")
    row = db.scalar(select(Call).where(Call.call_id == call_id))
    if row is None:
        kind = "web" if call.get("call_type") == "web_call" else (call.get("direction") or "inbound")
        row = Call(company_id=company.id, call_id=call_id, direction=kind)
        if kind == "web" and (call.get("metadata") or {}).get("look"):
            row.purpose = plans.TEAM_TEST
        db.add(row)
    elif row.company_id != company.id:
        return
    row.from_number = call.get("from_number") or row.from_number
    row.to_number = call.get("to_number") or row.to_number
    row.started_at = _iso(call.get("start_timestamp")) or row.started_at
    first_end = event == "call_ended" and row.ended_at is None
    if event in {"call_ended", "call_analyzed"}:
        start, end = call.get("start_timestamp"), call.get("end_timestamp")
        row.ended_at = _iso(end) or row.ended_at
        if isinstance(start, (int, float)) and isinstance(end, (int, float)):
            row.duration_sec = round((end - start) / 1000)
        row.ended_because = call.get("disconnection_reason") or row.ended_because
        row.transcript = call.get("transcript") or row.transcript
        row.recording_url = call.get("recording_url") or row.recording_url
    if first_end:
        _missed(db, company, row)
        if row.direction == "web" and not (call.get("metadata") or {}).get("look"):
            from . import trail

            trail.note(db, company, "call", f"Talked to the AI voice agent for {row.duration_sec or 0} seconds")
    if event != "call_analyzed":
        return
    a = call.get("call_analysis") or {}
    mine = a.get("custom_analysis_data") or {}
    lead = str(mine.get("lead_status") or "").lower()
    row.summary = a.get("call_summary") or row.summary
    row.sentiment = a.get("user_sentiment") or row.sentiment
    row.lead_status = lead if lead in LEAD_CHOICES else row.lead_status
    row.caller_name = str(mine.get("customer_name") or "")[:160] or row.caller_name
    row.caller_phone = crm.phone_norm(str(mine.get("customer_phone") or ""), company.country_code) or row.caller_phone
    row.reason = str(mine.get("reason") or "")[:300] or row.reason
    row.booked = bool(mine.get("booked")) or row.booked
    row.next_step = str(mine.get("next_step") or "")[:500] or row.next_step
    _to_crm(db, company, row)


def _missed(db: Session, company: Company, row: Call) -> None:
    """Nobody talked: they did not pick up our call, or hung up before saying anything. Write to them on WhatsApp."""
    from . import automation

    reason = (row.ended_because or "").lower()
    if row.direction == "outbound" and (reason.startswith("dial_") or "voicemail" in reason):
        contact = db.get(Contact, row.contact_id) if row.contact_id else None
        if contact:
            crm.log(db, company.id, contact.id, "call", "The AI called: no answer.")
            automation.missed_call(db, company, contact, outbound=True)
    elif row.direction == "inbound" and (row.duration_sec or 0) < 8 and not (row.transcript or "").strip():
        phone = crm.phone_norm(row.from_number, company.country_code)
        if phone:
            contact = crm.upsert_contact(db, company, phone=phone, source="call")
            row.contact_id = row.contact_id or contact.id
            automation.missed_call(db, company, contact, outbound=False)


def _to_crm(db: Session, company: Company, row: Call) -> None:
    """Put the call on the contact's timeline, update their lead mark, and add the follow-up."""
    contact = db.get(Contact, row.contact_id) if row.contact_id else None
    if contact is None:
        visit = db.scalar(select(Appointment).where(Appointment.call_id == row.call_id).order_by(Appointment.id.desc()))
        contact = db.get(Contact, visit.contact_id) if visit and visit.contact_id else None
    if contact is None:
        their_number = row.to_number if row.direction == "outbound" else row.from_number
        phone = row.caller_phone or crm.phone_norm(their_number, company.country_code)
        if phone and (row.caller_name or row.lead_status in {"hot", "follow_up"}):
            contact = crm.upsert_contact(db, company, name=row.caller_name, phone=phone, source="call", interest=row.reason)
    if contact is None:
        return
    first_time = row.contact_id is None
    row.contact_id = contact.id
    if row.lead_status and (contact.lead_status != "hot" or row.lead_status == "hot"):
        contact.lead_status = row.lead_status   # a hot lead is not cooled by one quiet call
    if first_time:
        mins = f" ({row.duration_sec // 60}m {row.duration_sec % 60}s)" if row.duration_sec else ""
        crm.log(db, company.id, contact.id, "call", f"{row.direction.capitalize()} call{mins}: {row.summary or row.reason or 'no summary'}")
    if row.next_step and not row.booked:
        crm.add_task(db, company, row.next_step, contact_id=contact.id, source="call", ref=f"call:{row.call_id}")


# ------------------------------------------------------------------ calling a contact

def call_problem(db: Session, company: Company, contact: Contact) -> str | None:
    s = settings()
    if not s.retell_api_key:
        return "The call agent is not connected yet (no voice key on the server)."
    if not agent_for(db, company):
        return "The call agent is not set up yet. An admin must run Set up voice agents."
    if not plans.calls_ok(db, company):
        return plans.limit_note() if company.is_demo else "This month's call minutes are used up. Upgrade the plan to keep calling."
    if not (company.voice_from_number or s.voice_from_number):
        return "No phone number to call from yet. Add one in Settings, Channels."
    if not contact.phone:
        return "This contact has no phone number."
    if contact.do_not_call:
        return "This contact asked not to be called."
    hour = schedule.now(company).hour
    if not CALL_HOURS[0] <= hour < CALL_HOURS[1]:
        return "Calls go out 9 AM to 6 PM only (UAE rules). Try again then, or add a follow-up."
    return None


def place_call(db: Session, company: Company, contact: Contact, purpose: str) -> Call:
    s = settings()
    variables = prompts.voice_variables(company, purpose=purpose, customer_name=contact.name, customer_phone=crm.phone_said(contact.phone))
    # the voice platform only knows a number written like +19386669504: no spaces, brackets or dashes
    from_number = "+" + "".join(ch for ch in (company.voice_from_number or s.voice_from_number) if ch.isdigit())
    try:
        made = Platform(s.retell_api_key).phone_call({
            "from_number": from_number,
            "to_number": "+" + "".join(ch for ch in contact.phone if ch.isdigit()),
            "override_agent_id": agent_for(db, company),
            "metadata": {"company_id": str(company.id), "contact_id": str(contact.id)},
            "retell_llm_dynamic_variables": variables,
        })
    except RuntimeError as exc:
        if "404" in str(exc):
            raise RuntimeError(f"the voice platform does not know the number {from_number}. In Settings, 'Phone number for AI calls' must be the "
                               "number bought in the same voice account as the key in Connections") from exc
        raise
    row = Call(company_id=company.id, call_id=str(made.get("call_id") or ""), contact_id=contact.id, direction="outbound",
               purpose=purpose[:300], from_number=made.get("from_number") or "", to_number=made.get("to_number") or "",
               started_at=datetime.now(timezone.utc))
    db.add(row)
    crm.log(db, company.id, contact.id, "call", f"AI call started: {purpose}")
    return row


def web_call_config(db: Session, company: Company, team: bool = False) -> dict:
    """What a browser needs to talk to this company's agent. A demo gets a short test (our own team: no limit)."""
    s = settings()
    agent = agent_for(db, company)
    left = None if team else plans.seconds_left(db, company)
    allowed = team or (plans.calls_ok(db, company) and (left is None or left >= 15))
    return {"ready": bool(s.retell_public_key and agent and allowed), "public_key": s.retell_public_key, "agent_id": agent,
            "variables": prompts.voice_variables(company), "metadata": {"company_id": str(company.id)},
            "seconds_left": left, "limit_note": plans.limit_note() if (company.is_demo and not team and not allowed) else "",
            "after_note": plans.limit_note() if (company.is_demo and not team) else ""}


def main() -> int:
    if "--dry-run" in sys.argv:
        n = niche(sys.argv[-1]) if sys.argv[-1] in NICHES else NICHES["real_estate"]
        print(json.dumps({"llm": llm_body(n), "agent": agent_body(n, "<llm>", "<voice>")}, indent=2))
        return 0
    try:
        for line in setup_agents():
            print(line)
    except RuntimeError as exc:
        print(exc)
        return 1
    print("Done. The agent ids are saved in the database.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
