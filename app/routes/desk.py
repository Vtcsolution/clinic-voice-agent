"""The company dashboard's data: overview, contacts and pipeline, calls, calendar,
inbox, follow-ups, catalogue, reminders, team and settings. Everything is scoped to
the signed-in person's company.
"""

import csv
import io
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import automation, channels, chat, crm, leads, plans, schedule, social, voice, whatsapp
from ..config import settings
from ..deps import Limiter, Me, db_session, member, no_cross_site, owner
from ..models import Activity, AdCost, Appointment, Broadcast, Call, Company, Contact, Conversation, Item, Message, Task, User
from ..niches import niche
from ..security import aware, encrypt
from .. import campaigns, demo, reports, trail

router = APIRouter(prefix="/api", dependencies=[Depends(no_cross_site)])


def iso(dt: datetime | None) -> str | None:
    dt = aware(dt)
    return dt.isoformat(timespec="seconds") if dt else None


def _get(db: Session, model, row_id: int, company: Company):  # noqa: ANN001
    row = db.get(model, row_id)
    if row is None or getattr(row, "company_id", None) != company.id:
        raise HTTPException(status_code=404, detail="Not found.")
    return row


def contact_out(c: Contact, owners: dict[int, str] | None = None) -> dict:
    return {"id": c.id, "name": c.name, "phone": crm.phone_said(c.phone), "email": c.email, "source": c.source, "stage": c.stage,
            "lead_status": c.lead_status, "value": c.value, "interest": c.interest, "notes": c.notes, "details": c.details or {},
            "owner_id": c.owner_id, "owner": (owners or {}).get(c.owner_id or 0, ""), "do_not_call": c.do_not_call,
            "no_marketing": c.no_marketing, "ad": " / ".join(x for x in (c.campaign, c.ad_name) if x), "visits": c.visits, "rating": c.rating,
            "followups_running": c.nurture_next_at is not None,
            "created_at": iso(c.created_at), "last_activity_at": iso(c.last_activity_at)}


def call_out(c: Call, names: dict[int, str] | None = None) -> dict:
    return {"id": c.id, "call_id": c.call_id, "direction": c.direction, "purpose": c.purpose, "from": c.from_number, "to": c.to_number,
            "started_at": iso(c.started_at), "duration_sec": c.duration_sec, "summary": c.summary, "lead_status": c.lead_status,
            "caller_name": c.caller_name or (names or {}).get(c.contact_id or 0, ""), "caller_phone": crm.phone_said(c.caller_phone),
            "reason": c.reason, "booked": c.booked, "next_step": c.next_step, "transcript": c.transcript, "recording_url": c.recording_url,
            "contact_id": c.contact_id, "ended": bool(c.ended_at), "analyzed": bool(c.summary)}


def task_out(t: Task, names: dict[int, str] | None = None) -> dict:
    return {"id": t.id, "title": t.title, "due_at": iso(t.due_at), "status": t.status, "source": t.source, "contact_id": t.contact_id,
            "contact": (names or {}).get(t.contact_id or 0, ""), "done_at": iso(t.done_at), "created_at": iso(t.created_at)}


def _names(db: Session, ids) -> dict[int, str]:  # noqa: ANN001
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return {c.id: c.name or crm.phone_said(c.phone) for c in db.scalars(select(Contact).where(Contact.id.in_(ids)))}


def _local_day_start(company: Company, d: date) -> datetime:
    return datetime.combine(d, datetime.min.time(), schedule.now(company).tzinfo).astimezone(timezone.utc)


# ------------------------------------------------------------------ overview

@router.get("/overview")
def overview(me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    c = me.company
    today = schedule.now(c).date()
    start, week = _local_day_start(c, today), _local_day_start(c, today - timedelta(days=6))
    q = select(func.count()).select_from(Contact).where(Contact.company_id == c.id)
    calls = select(func.count()).select_from(Call).where(Call.company_id == c.id)
    stages = c.stages or niche(c.niche).stages
    per_stage = dict(db.execute(select(Contact.stage, func.count()).where(Contact.company_id == c.id).group_by(Contact.stage)).all())
    value = dict(db.execute(select(Contact.stage, func.sum(Contact.value)).where(Contact.company_id == c.id).group_by(Contact.stage)).all())
    todays = list(db.scalars(select(Appointment).where(Appointment.company_id == c.id, Appointment.day == today, Appointment.status == "booked")
                             .order_by(Appointment.time)))
    due = list(db.scalars(select(Task).where(Task.company_id == c.id, Task.status == "open").order_by(Task.due_at.is_(None), Task.due_at).limit(6)))
    recent = list(db.scalars(select(Activity).where(Activity.company_id == c.id).order_by(Activity.id.desc()).limit(12)))
    names = _names(db, [a.contact_id for a in todays] + [t.contact_id for t in due] + [a.contact_id for a in recent])
    asked = list(db.scalars(select(Appointment).where(Appointment.company_id == c.id, Appointment.approval == "waiting", Appointment.status == "booked")
                            .order_by(Appointment.day, Appointment.time).limit(20)))
    contacts = {x.id: x for x in db.scalars(select(Contact).where(Contact.id.in_([a.contact_id for a in todays + asked if a.contact_id])))}
    return {
        "today_said": schedule.day_said(today),
        "stats": {
            "new_today": db.scalar(q.where(Contact.created_at >= start)),
            "new_week": db.scalar(q.where(Contact.created_at >= week)),
            "hot": db.scalar(q.where(Contact.lead_status == "hot")),
            "contacts": db.scalar(q),
            "calls_today": db.scalar(calls.where(Call.started_at >= start)),
            "calls_week": db.scalar(calls.where(Call.started_at >= week)),
            "bookings_today": len(todays),
            "bookings_week": db.scalar(select(func.count()).select_from(Appointment).where(
                Appointment.company_id == c.id, Appointment.created_at >= week, Appointment.status != "cancelled")),
            "unread": db.scalar(select(func.coalesce(func.sum(Conversation.unread), 0)).where(Conversation.company_id == c.id)),
            "tasks_open": db.scalar(select(func.count()).select_from(Task).where(Task.company_id == c.id, Task.status == "open")),
            "ai_booked_week": db.scalar(select(func.count()).select_from(Appointment).where(
                Appointment.company_id == c.id, Appointment.created_at >= week, Appointment.source.in_(["call", "chat", "whatsapp"]))),
        },
        "pipeline": [{"key": s["key"], "label": s["label"], "count": per_stage.get(s["key"], 0), "value": value.get(s["key"]) or 0} for s in stages],
        "setup": [
            # the easiest order: the AI learns the business by itself, they try it, then the leads and posts start coming
            {"key": "learn", "done": bool((c.knowledge or "").strip()) and bool(db.scalar(select(func.count()).select_from(Item).where(Item.company_id == c.id))),
             "website": c.website},
            {"key": "talk", "done": bool(db.scalar(calls)) or bool(db.scalar(select(func.count()).select_from(Conversation).where(Conversation.company_id == c.id)))},
            {"key": "site", "done": bool(c.site_seen_at)},
            {"key": "channels", "done": bool(c.wa_phone_number_id) or bool(c.fb_page_id or c.ig_account_id)},
            {"key": "social", "done": bool(social.auto(c)["on"]), "ready": bool(social.ready_platforms(c))},
            {"key": "team", "done": (db.scalar(select(func.count()).select_from(User).where(User.company_id == c.id)) or 0) > 1},
        ],
        "today": [schedule.as_row(a, contacts.get(a.contact_id)) for a in todays],
        "waiting": [schedule.as_row(a, contacts.get(a.contact_id)) for a in asked],
        "tasks": [task_out(t, names) for t in due],
        "activity": [{"kind": a.kind, "text": a.text, "contact_id": a.contact_id, "contact": names.get(a.contact_id or 0, ""), "at": iso(a.created_at)}
                     for a in recent],
    }


# ------------------------------------------------------------------ contacts and pipeline

class ContactIn(BaseModel):
    name: str = Field(default="", max_length=160)
    phone: str = Field(default="", max_length=40)
    email: str = Field(default="", max_length=200)
    stage: str | None = Field(default=None, max_length=40)
    lead_status: str | None = Field(default=None, max_length=20)
    value: int | None = Field(default=None, ge=0, le=10**11)
    interest: str | None = Field(default=None, max_length=300)
    notes: str | None = Field(default=None, max_length=5000)
    details: dict | None = None
    owner_id: int | None = None
    do_not_call: bool | None = None
    no_marketing: bool | None = None
    source: str = Field(default="manual", max_length=20)


@router.get("/contacts")
def contacts(q: str = "", stage: str = "", lead: str = "", source: str = "", page: int = 1, me: Me = Depends(member),
             db: Session = Depends(db_session)) -> dict:
    c = me.company
    where = [Contact.company_id == c.id]
    if q.strip():
        like = f"%{q.strip().lower()}%"
        digits = crm.phone_norm(q, c.country_code) if any(ch.isdigit() for ch in q) else ""
        where.append(or_(func.lower(Contact.name).like(like), func.lower(Contact.email).like(like), func.lower(Contact.interest).like(like),
                         *( [Contact.phone.like(f"%{digits[-9:]}%")] if digits else [])))
    if stage:
        where.append(Contact.stage == stage)
    if lead:
        where.append(Contact.lead_status == lead)
    if source:
        where.append(Contact.source == source)
    total = db.scalar(select(func.count()).select_from(Contact).where(*where))
    size = 50
    rows = db.scalars(select(Contact).where(*where).order_by(Contact.last_activity_at.desc()).offset((max(page, 1) - 1) * size).limit(size))
    owners = {u.id: u.name or u.email for u in db.scalars(select(User).where(User.company_id == c.id))}
    return {"contacts": [contact_out(x, owners) for x in rows], "total": total, "page": page, "pages": max(1, -(-total // size))}


@router.get("/pipeline")
def pipeline(me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    c = me.company
    rows = list(db.scalars(select(Contact).where(Contact.company_id == c.id).order_by(Contact.last_activity_at.desc()).limit(600)))
    stages = c.stages or niche(c.niche).stages
    return {"stages": [{**s, "contacts": [contact_out(x) for x in rows if x.stage == s["key"]][:100]} for s in stages]}


def _apply(db: Session, me: Me, x: Contact, body: ContactIn) -> None:
    c = me.company
    if body.name:
        x.name = body.name.strip()
    if body.phone:
        p = crm.phone_norm(body.phone, c.country_code)
        other = crm.find_contact(db, c, p)
        if other and other.id != x.id:
            raise HTTPException(status_code=409, detail=f"{other.name or 'Someone'} already has that number.")
        x.phone = p
    if body.email:
        x.email = body.email.strip()
    if body.stage is not None:
        crm.set_stage(db, c, x, body.stage, me.user.id)
    if body.lead_status is not None and body.lead_status in {"", "hot", "follow_up", "cold"}:
        x.lead_status = body.lead_status
    for key in ("value", "interest", "notes", "do_not_call", "no_marketing"):
        v = getattr(body, key)
        if v is not None:
            setattr(x, key, v)
    if body.details is not None:
        allowed = {f["key"] for f in niche(c.niche).contact_fields}
        x.details = {k: str(v)[:200] for k, v in body.details.items() if k in allowed and v not in (None, "")}
    if body.owner_id is not None:
        ok = body.owner_id == 0 or db.scalar(select(User.id).where(User.id == body.owner_id, User.company_id == c.id))
        if not ok:
            raise HTTPException(status_code=400, detail="That person is not on the team.")
        x.owner_id = body.owner_id or None


@router.post("/contacts")
def add_contact(body: ContactIn, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    c = me.company
    if not body.name.strip() and not body.phone.strip():
        raise HTTPException(status_code=422, detail="A name or a phone number is needed.")
    p = crm.phone_norm(body.phone, c.country_code)
    if p and crm.find_contact(db, c, p):
        raise HTTPException(status_code=409, detail="A contact with that phone number already exists.")
    x = crm.upsert_contact(db, c, name=body.name, phone=body.phone, email=body.email,
                           source=body.source if body.source in {"manual", "form", "import", "walk_in", "referral"} else "manual")
    _apply(db, me, x, body.model_copy(update={"phone": ""}))
    x.owner_id = x.owner_id or me.user.id if me.user.company_id else x.owner_id
    return {"ok": True, "id": x.id}


@router.get("/contacts/{contact_id}")
def contact(contact_id: int, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    c = me.company
    x = _get(db, Contact, contact_id, c)
    owners = {u.id: u.name or u.email for u in db.scalars(select(User).where(User.company_id == c.id))}
    timeline = db.scalars(select(Activity).where(Activity.contact_id == x.id).order_by(Activity.id.desc()).limit(100))
    bookings = db.scalars(select(Appointment).where(Appointment.contact_id == x.id).order_by(Appointment.day.desc(), Appointment.time.desc()).limit(30))
    calls = db.scalars(select(Call).where(Call.contact_id == x.id).order_by(Call.id.desc()).limit(30))
    tasks = db.scalars(select(Task).where(Task.contact_id == x.id).order_by(Task.status, Task.id.desc()).limit(30))
    convs = db.scalars(select(Conversation).where(Conversation.contact_id == x.id))
    problem = voice.call_problem(db, c, x)
    return {
        "contact": contact_out(x, owners),
        "timeline": [{"kind": a.kind, "text": a.text, "at": iso(a.created_at)} for a in timeline],
        "bookings": [schedule.as_row(a, x) for a in bookings],
        "calls": [call_out(k) for k in calls],
        "tasks": [task_out(t) for t in tasks],
        "conversations": [{"id": v.id, "channel": v.channel} for v in convs],
        "can_call": problem is None, "call_problem": problem,
        "team": [{"id": k, "name": v} for k, v in owners.items()],
    }


@router.patch("/contacts/{contact_id}")
def edit_contact(contact_id: int, body: ContactIn, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    x = _get(db, Contact, contact_id, me.company)
    _apply(db, me, x, body)
    return {"ok": True}


@router.delete("/contacts/{contact_id}")
def delete_contact(contact_id: int, me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    x = _get(db, Contact, contact_id, me.company)
    db.delete(x)
    return {"ok": True}


class NoteIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


@router.post("/contacts/{contact_id}/notes")
def add_note(contact_id: int, body: NoteIn, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    x = _get(db, Contact, contact_id, me.company)
    crm.log(db, me.company.id, x.id, "note", body.text.strip(), me.user.id)
    return {"ok": True}


class CallIn(BaseModel):
    purpose: str = Field(min_length=3, max_length=300)


@router.post("/contacts/{contact_id}/call")
def call_contact(contact_id: int, body: CallIn, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    """The AI call agent phones this contact now, with the purpose given."""
    c = me.company
    x = _get(db, Contact, contact_id, c)
    problem = voice.call_problem(db, c, x)
    if problem:
        raise HTTPException(status_code=409, detail=problem)
    try:
        voice.place_call(db, c, x, body.purpose.strip())
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=f"The call could not start: {str(exc)[:200]}") from exc
    return {"ok": True}


@router.get("/contacts.csv")
def export(me: Me = Depends(member), db: Session = Depends(db_session)) -> Response:
    c = me.company
    fields = niche(c.niche).contact_fields
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["name", "phone", "email", "stage", "lead", "value", "interest", "source", "created", *[f["key"] for f in fields]])
    for x in db.scalars(select(Contact).where(Contact.company_id == c.id).order_by(Contact.id)):
        w.writerow([x.name, crm.phone_said(x.phone), x.email, x.stage, x.lead_status, x.value, x.interest, x.source,
                    iso(x.created_at), *[(x.details or {}).get(f["key"], "") for f in fields]])
    return Response(out.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{c.slug}-contacts.csv"'})


class ImportIn(BaseModel):
    csv: str = Field(max_length=2_000_000)


@router.post("/contacts/import")
def import_contacts(body: ImportIn, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    """A CSV with a header row: name, phone, email, interest (other columns are kept when they match a field)."""
    c = me.company
    rows = list(csv.DictReader(io.StringIO(body.csv.strip())))
    if not rows:
        raise HTTPException(status_code=422, detail="The file is empty or has no header row.")
    keys = {f["key"] for f in niche(c.niche).contact_fields}
    added = updated = skipped = 0
    for r in rows[:5000]:
        r = {str(k or "").strip().lower(): str(v or "").strip() for k, v in r.items()}
        name, phone = r.get("name", ""), r.get("phone") or r.get("mobile") or r.get("whatsapp") or ""
        if not name and not phone:
            skipped += 1
            continue
        known = crm.find_contact(db, c, phone) if phone else None
        crm.upsert_contact(db, c, name=name, phone=phone, email=r.get("email", ""), source="import", interest=r.get("interest", ""),
                           details={k: r[k] for k in keys if r.get(k)})
        updated, added = (updated + 1, added) if known else (updated, added + 1)
    return {"ok": True, "added": added, "updated": updated, "skipped": skipped}


# ------------------------------------------------------------------ calls

@router.get("/calls")
def calls(lead: str = "", me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    c = me.company
    rows = list(db.scalars(select(Call).where(Call.company_id == c.id).order_by(func.coalesce(Call.started_at, Call.created_at).desc()).limit(300)))
    names = _names(db, [r.contact_id for r in rows])
    counts = {k: sum(1 for r in rows if r.lead_status == k) for k in ("hot", "follow_up", "cold")}
    return {"calls": [call_out(r, names) for r in rows if not lead or r.lead_status == lead], "counts": {"all": len(rows), **counts}}


# ------------------------------------------------------------------ calendar

@router.get("/calendar")
def calendar(start: str = "", me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    c = me.company
    first = schedule.parse_day(start) or schedule.now(c).date()
    monday = first - timedelta(days=first.weekday())
    days = [monday + timedelta(days=i) for i in range(7)]
    rows = list(db.scalars(select(Appointment).where(Appointment.company_id == c.id, Appointment.day.between(days[0], days[-1]),
                                                     Appointment.status != "cancelled").order_by(Appointment.day, Appointment.time)))
    contacts = {x.id: x for x in db.scalars(select(Contact).where(Contact.id.in_([a.contact_id for a in rows if a.contact_id])))}
    today = schedule.now(c).date()
    return {
        "label": f"{days[0].day} {days[0].strftime('%b')} to {days[-1].day} {days[-1].strftime('%b %Y')}",
        "start": monday.isoformat(), "previous": (monday - timedelta(days=7)).isoformat(), "next": (monday + timedelta(days=7)).isoformat(),
        "people": [r for r in schedule.resources(c) if r],
        "days": [{"day": d.isoformat(), "name": d.strftime("%a"), "number": d.day, "today": d == today,
                  "open": [f"{schedule.said(schedule._t(a))} to {schedule.said(schedule._t(b))}" for a, b in schedule.spans(c, d)],
                  "bookings": [schedule.as_row(a, contacts.get(a.contact_id)) for a in rows if a.day == d]} for d in days],
    }


@router.get("/calendar/open")
def calendar_open(day: str, what: str = "", person: str = "", me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    c = me.company
    d = schedule.parse_day(day)
    problem = schedule.why_not_day(c, d)
    if problem:
        return {"times": [], "problem": problem}
    minutes, _ = schedule.length_for(db, c, what)
    who = schedule.match_resource(c, person) if person else None
    return {"times": [{"time": t.strftime("%H:%M"), "said": schedule.said(t), "with": [r for r in free if r]}
                      for t, free in schedule.open_times(db, c, d, minutes, who)]}


class BookingIn(BaseModel):
    name: str = Field(max_length=160)
    phone: str = Field(max_length=40)
    day: str
    time: str
    what: str = Field(default="", max_length=300)
    person: str = Field(default="", max_length=80)


@router.post("/bookings")
def add_booking(body: BookingIn, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    made = schedule.book(db, me.company, name=body.name, phone=body.phone, day=body.day, time_text=body.time, what=body.what,
                         resource=body.person, source="manual")
    if not made["ok"]:
        raise HTTPException(status_code=409, detail=made["problem"])
    return made


@router.post("/bookings/{booking_id}/{to}")
def set_booking(booking_id: int, to: str, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    if to not in {"cancelled", "done", "no_show", "booked"}:
        raise HTTPException(status_code=404, detail="Unknown step.")
    a = _get(db, Appointment, booking_id, me.company)
    before, a.status = a.status, to
    if to == "done" and before != "done":
        automation.visit_done(db, me.company, a)
    if to == "cancelled" and before == "booked":
        automation.slot_freed(db, me.company, a)
    words = {"cancelled": "Cancelled", "done": "Marked done", "no_show": "Marked no-show", "booked": "Booked again"}[to]
    crm.log(db, me.company.id, a.contact_id, "booking", f"{words}: {a.what}, {schedule.day_said(a.day)} at {a.time}.", me.user.id)
    return {"ok": True}


# ------------------------------------------------------------------ inbox

def conv_out(v: Conversation, names: dict[int, str], last: dict[int, str]) -> dict:
    return {"id": v.id, "channel": v.channel, "channel_name": channels.NAMES.get(v.channel, v.channel),
            "name": names.get(v.contact_id or 0) or v.visitor_name or
            (f"+{v.external_id}" if v.channel == "whatsapp" else f"{channels.NAMES.get(v.channel, 'Website')} visitor"),
            "contact_id": v.contact_id, "ai_on": v.ai_on, "unread": v.unread, "last": last.get(v.id, ""),
            "at": iso(v.last_message_at), "can_write": channels.can_write(v)}


@router.get("/inbox")
def inbox(channel: str = "", me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    c = me.company
    where = [Conversation.company_id == c.id]
    if channel:
        where.append(Conversation.channel == channel)
    rows = list(db.scalars(select(Conversation).where(*where).order_by(Conversation.last_message_at.desc()).limit(200)))
    names = _names(db, [v.contact_id for v in rows])
    last = {}
    if rows:
        newest = select(Message.conversation_id, func.max(Message.id).label("m")).where(
            Message.conversation_id.in_([v.id for v in rows])).group_by(Message.conversation_id).subquery()
        last = {cid: text for cid, text in db.execute(select(Message.conversation_id, Message.text).join(newest, Message.id == newest.c.m))}
    return {"conversations": [conv_out(v, names, last) for v in rows],
            "whatsapp": whatsapp.connected(c), "ai_chat_on": c.ai_chat_on}


@router.get("/inbox/{conv_id}")
def conversation(conv_id: int, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    v = _get(db, Conversation, conv_id, me.company)
    v.unread = 0
    msgs = db.scalars(select(Message).where(Message.conversation_id == v.id).order_by(Message.id.desc()).limit(200))
    names = _names(db, [v.contact_id])
    return {"conversation": conv_out(v, names, {}),
            "messages": [{"id": m.id, "role": m.role, "text": m.text, "at": iso(m.created_at), "status": m.status} for m in list(msgs)[::-1]]}


class SendIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


@router.post("/inbox/{conv_id}/send")
def send(conv_id: int, body: SendIn, request: Request, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    """A person writes. The AI stops answering this chat until it is handed back."""
    c = me.company
    v = _get(db, Conversation, conv_id, c)
    status, ext = "", ""
    if v.channel != "web":
        if not channels.can_write(v):
            raise HTTPException(status_code=409, detail="A free reply is allowed only within 24 hours of their last message. Call them, or wait for them to write.")
        ok, ext = channels.deliver(c, v, body.text)
        if not ok:
            raise HTTPException(status_code=502, detail=f"It was not sent: {ext}")
        status = "sent"
    chat.add(db, v, "staff", body.text.strip(), external_id=ext if v.channel != "web" else "", status=status)
    v.ai_on = False
    v.unread = 0
    trail.note(db, c, "reply", f"Answered a chat by hand in the Inbox: {trail.said(body.text)}", request)
    return {"ok": True}


class AiIn(BaseModel):
    on: bool


@router.post("/inbox/{conv_id}/ai")
def hand_to_ai(conv_id: int, body: AiIn, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    v = _get(db, Conversation, conv_id, me.company)
    v.ai_on = body.on
    return {"ok": True}


# ------------------------------------------------------------------ follow-ups

class TaskIn(BaseModel):
    title: str = Field(min_length=2, max_length=500)
    contact_id: int | None = None
    due_at: str = ""


@router.get("/tasks")
def tasks(me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    c = me.company
    rows = list(db.scalars(select(Task).where(Task.company_id == c.id).order_by(Task.status, Task.due_at.is_(None), Task.due_at, Task.id.desc()).limit(400)))
    names = _names(db, [t.contact_id for t in rows])
    now = datetime.now(timezone.utc)
    out = [task_out(t, names) | {"late": t.status == "open" and t.due_at is not None and aware(t.due_at) < now} for t in rows]
    return {"open": [t for t in out if t["status"] == "open"], "done": [t for t in out if t["status"] == "done"][:40]}


@router.post("/tasks")
def add_task(body: TaskIn, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    c = me.company
    if body.contact_id:
        _get(db, Contact, body.contact_id, c)
    due = None
    if body.due_at:
        try:
            due = datetime.fromisoformat(body.due_at)
            due = (due if due.tzinfo else due.replace(tzinfo=schedule.now(c).tzinfo)).astimezone(timezone.utc)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="The due time is not a date.") from exc
    crm.add_task(db, c, body.title, contact_id=body.contact_id, due_at=due, assigned_to=me.user.id if me.user.company_id else None)
    return {"ok": True}


@router.post("/tasks/{task_id}/{to}")
def set_task(task_id: int, to: str, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    if to not in {"done", "open"}:
        raise HTTPException(status_code=404, detail="Unknown step.")
    t = _get(db, Task, task_id, me.company)
    t.status = to
    t.done_at = datetime.now(timezone.utc) if to == "done" else None
    if to == "done" and t.contact_id:
        crm.log(db, me.company.id, t.contact_id, "task", f"Done: {t.title}", me.user.id)
    return {"ok": True}


# ------------------------------------------------------------------ catalogue

class ItemIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    price: int = Field(default=0, ge=0, le=10**11)
    price_note: str = Field(default="", max_length=60)
    category: str = Field(default="", max_length=60)
    minutes: int = Field(default=0, ge=0, le=24 * 60)
    recall_days: int = Field(default=0, ge=0, le=3650)
    details: dict = {}
    active: bool = True


def item_out(i: Item) -> dict:
    return {"id": i.id, "title": i.title, "price": i.price, "price_note": i.price_note, "category": i.category, "minutes": i.minutes,
            "recall_days": i.recall_days, "details": i.details or {}, "active": i.active}


@router.get("/items")
def items(me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    rows = db.scalars(select(Item).where(Item.company_id == me.company.id).order_by(Item.active.desc(), Item.category, Item.title))
    return {"items": [item_out(i) for i in rows]}


def _item_details(me: Me, d: dict) -> dict:
    keys = {f["key"] for f in niche(me.company.niche).item_fields}
    return {k: str(v)[:200] for k, v in (d or {}).items() if k in keys and v not in (None, "")}


@router.post("/items")
def add_item(body: ItemIn, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    i = Item(company_id=me.company.id, **body.model_dump(exclude={"details"}), details=_item_details(me, body.details))
    db.add(i)
    db.flush()
    found = _matches(db, me.company, i)
    if found:
        names = ", ".join(x.name or crm.phone_said(x.phone) for x in found[:6])
        crm.add_task(db, me.company, f"New {niche(me.company.niche).item.lower()} \"{i.title}\" fits {len(found)} waiting: {names}. Tell them.",
                     source="auto", ref=f"match:{i.id}")
    return {"ok": True, "id": i.id, "matches": len(found)}


def _matches(db: Session, company: Company, i: Item) -> list[Contact]:
    keys = crm.stage_keys(company)
    open_people = list(db.scalars(select(Contact).where(Contact.company_id == company.id, Contact.stage.not_in(keys[-2:])).limit(3000)))
    return leads.matches(open_people, i)


@router.get("/items/{item_id}/matches")
def item_matches(item_id: int, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    """Open leads whose wishes fit this property or car."""
    i = _get(db, Item, item_id, me.company)
    return {"contacts": [contact_out(x) for x in _matches(db, me.company, i)]}


@router.put("/items/{item_id}")
def edit_item(item_id: int, body: ItemIn, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    i = _get(db, Item, item_id, me.company)
    for k, v in body.model_dump(exclude={"details"}).items():
        setattr(i, k, v)
    i.details = _item_details(me, body.details)
    return {"ok": True}


@router.delete("/items/{item_id}")
def delete_item(item_id: int, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    db.delete(_get(db, Item, item_id, me.company))
    return {"ok": True}


# ------------------------------------------------------------------ reminders

@router.get("/reminders")
def reminders(me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    c = me.company
    today = schedule.now(c).date()
    rows = list(db.scalars(select(Appointment).where(Appointment.company_id == c.id, Appointment.status == "booked",
                                                     Appointment.day.between(today, today + timedelta(days=7))).order_by(Appointment.day, Appointment.time)))
    contacts = {x.id: x for x in db.scalars(select(Contact).where(Contact.id.in_([a.contact_id for a in rows if a.contact_id])))}
    auto = whatsapp.connected(c) and bool(c.wa_reminder_template) and c.reminders_on
    return {"auto": auto, "whatsapp": whatsapp.connected(c), "template": c.wa_reminder_template,
            "bookings": [schedule.as_row(a, contacts.get(a.contact_id)) | {"message": reminder_text(c, a)} for a in rows]}


def reminder_text(c: Company, a: Appointment) -> str:
    t = schedule.parse_time(a.time)
    return (f"Hi, this is {c.name}. A reminder of your {a.what or niche(c.niche).booking.lower()} on {schedule.day_said(a.day)} "
            f"at {schedule.said(t) if t else a.time}. Reply YES to confirm, or tell us if you need to change it.")


@router.post("/reminders/{booking_id}/{to}")
def set_reminder(booking_id: int, to: str, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    if to not in {"sent", "confirmed", "reset"}:
        raise HTTPException(status_code=404, detail="Unknown step.")
    a = _get(db, Appointment, booking_id, me.company)
    a.reminder_status = "" if to == "reset" else to
    a.reminder_at = datetime.now(timezone.utc)
    return {"ok": True}


# ------------------------------------------------------------------ team

class MemberIn(BaseModel):
    email: str = Field(max_length=200)
    name: str = Field(default="", max_length=120)
    role: str = "staff"


@router.get("/team")
def team(me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    rows = db.scalars(select(User).where(User.company_id == me.company.id).order_by(User.id))
    return {"team": [{"id": u.id, "name": u.name, "email": u.email, "role": u.role, "active": u.active, "last_login_at": iso(u.last_login_at)}
                     for u in rows]}


@router.post("/team")
def invite(body: MemberIn, me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    email = body.email.strip().lower()
    if "@" not in email:
        raise HTTPException(status_code=422, detail="That is not an email address.")
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(status_code=409, detail="That email already has an account.")
    if not plans.users_ok(db, me.company):
        raise HTTPException(status_code=409, detail="Your plan's number of people is reached. Upgrade the plan to add more.")
    u = demo.add_user(db, me.company, email, body.name, "owner" if body.role == "owner" else "staff")
    token = demo.magic_link(db, u, "invite", days=7)
    return {"ok": True, "link": f"{settings().public_base_url}/go/{token}"}


class ActiveIn(BaseModel):
    active: bool


@router.post("/team/{user_id}/active")
def team_active(user_id: int, body: ActiveIn, me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    u = db.get(User, user_id)
    if u is None or u.company_id != me.company.id or u.id == me.user.id:
        raise HTTPException(status_code=404, detail="Not found.")
    u.active = body.active
    return {"ok": True}


# ------------------------------------------------------------------ settings

class SettingsIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    city: str = Field(default="Dubai", max_length=80)
    address: str = Field(default="", max_length=300)
    phone: str = Field(default="", max_length=40)
    email: str = Field(default="", max_length=200)
    website: str = Field(default="", max_length=300)
    hours: dict
    slot_minutes: int = Field(ge=10, le=240)
    resources: list[str] = Field(default_factory=list, max_length=50)
    agent_name: str = Field(min_length=2, max_length=60)
    greeting: str = Field(default="", max_length=400)
    knowledge: str = Field(default="", max_length=20000)
    ai_chat_on: bool = True
    reminders_on: bool = True
    voice_from_number: str = Field(default="", max_length=30)


def _clean_hours(raw: dict) -> dict:
    out = {}
    for day in map(str, range(7)):
        spans = []
        for span in (raw or {}).get(day) or []:
            if isinstance(span, (list, tuple)) and len(span) == 2:
                a, b = schedule.parse_time(str(span[0])), schedule.parse_time(str(span[1]))
                if a and b and b > a:
                    spans.append([a.strftime("%H:%M"), b.strftime("%H:%M")])
        if spans:
            out[day] = spans
    return out


@router.get("/settings")
def get_settings(me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    c = me.company
    s = settings()
    base = s.public_base_url
    return {
        "business": {"name": c.name, "city": c.city, "address": c.address, "phone": c.phone, "email": c.email, "website": c.website,
                     "hours": c.hours or {}, "slot_minutes": c.slot_minutes, "resources": c.resources or [], "agent_name": c.agent_name,
                     "greeting": c.greeting, "knowledge": c.knowledge, "ai_chat_on": c.ai_chat_on, "reminders_on": c.reminders_on,
                     "voice_from_number": c.voice_from_number},
        "hours_said": schedule.hours_said(c),
        "links": {"page": f"{base}/c/{c.slug}", "widget": f'<script src="{base}/widget.js" data-key="{c.chat_key}" async></script>'},
        "channels": [
            {"name": "AI call agent (web)", "on": bool(s.retell_public_key and voice.agent_for(db, c)),
             "note": "Talks to callers from the business page and the website."},
            {"name": "AI call agent (phone)", "on": bool(s.retell_api_key and voice.agent_for(db, c) and (c.voice_from_number or s.voice_from_number)),
             "note": "Calls leads back and answers the business number. Needs a phone number on the voice platform."},
            {"name": "AI chat on the website", "on": bool(s.anthropic_api_key and c.ai_chat_on), "note": "Paste the chat code into the website."},
            {"name": "WhatsApp", "on": whatsapp.connected(c), "note": "Connect the business WhatsApp number below."},
            {"name": "Facebook lead ads, Messenger, Instagram", "on": channels.meta_connected(c),
             "note": "Leads from ad forms are answered at once; page and Instagram messages land in the Inbox."},
            {"name": "Portal lead emails", "on": bool(c.imap_host and c.imap_user and c.imap_password),
             "note": "Property Finder, Bayut, Dubizzle and other lead emails become leads."},
            {"name": "WhatsApp reminders", "on": whatsapp.connected(c) and bool(c.wa_reminder_template) and c.reminders_on,
             "note": "Sent the day before each booking, with an approved WhatsApp template."},
        ],
        "meta": {"page_id": c.fb_page_id, "ig_id": c.ig_account_id, "has_token": bool(c.fb_page_token), "webhook": f"{base}/meta/webhook"},
        "mailbox": {"host": c.imap_host, "user": c.imap_user, "has_password": bool(c.imap_password)},
        "lead_webhook": f"{base}/leads/{c.chat_key}",
        "calendar_feed": f"{base}/cal/{_cal_token(c)}.ics",
        "whatsapp": {"phone_number_id": c.wa_phone_number_id, "has_token": bool(c.wa_token), "template": c.wa_reminder_template,
                     "language": c.wa_template_language, "webhook": f"{base}/whatsapp/webhook"},
    }


def _cal_token(c: Company) -> str:
    if not c.cal_token:
        import secrets

        c.cal_token = secrets.token_urlsafe(18)
    return c.cal_token


@router.put("/settings")
def save_settings(body: SettingsIn, me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    c = db.get(Company, me.company.id)
    data = body.model_dump()
    data["hours"] = _clean_hours(body.hours)
    data["resources"] = [r.strip()[:80] for r in body.resources if r.strip()]
    data["voice_from_number"] = ("+" + crm.phone_norm(body.voice_from_number, c.country_code)) if body.voice_from_number.strip() else ""
    for k, v in data.items():
        setattr(c, k, v)
    return {"ok": True}


class WhatsAppIn(BaseModel):
    phone_number_id: str = Field(default="", max_length=40)
    token: str = Field(default="", max_length=1000)
    template: str = Field(default="", max_length=80)
    language: str = Field(default="en", max_length=10)


@router.put("/settings/whatsapp")
def save_whatsapp(body: WhatsAppIn, me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    c = db.get(Company, me.company.id)
    pid = "".join(ch for ch in body.phone_number_id if ch.isdigit())
    if pid and db.scalar(select(Company.id).where(Company.wa_phone_number_id == pid, Company.id != c.id)):
        raise HTTPException(status_code=409, detail="That WhatsApp number is connected to another business.")
    c.wa_phone_number_id = pid
    if body.token.strip():
        c.wa_token = encrypt(body.token.strip())
    if not pid:
        c.wa_token = ""
    c.wa_reminder_template = body.template.strip()
    c.wa_template_language = body.language.strip() or "en"
    return {"ok": True}


class MetaIn(BaseModel):
    page_id: str = Field(default="", max_length=40)
    ig_id: str = Field(default="", max_length=40)
    token: str = Field(default="", max_length=1000)


@router.put("/settings/meta")
def save_meta(body: MetaIn, me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    c = db.get(Company, me.company.id)
    page, ig = "".join(ch for ch in body.page_id if ch.isdigit()), "".join(ch for ch in body.ig_id if ch.isdigit())
    for column, value in ((Company.fb_page_id, page), (Company.ig_account_id, ig)):
        if value and db.scalar(select(Company.id).where(column == value, Company.id != c.id)):
            raise HTTPException(status_code=409, detail="That page or account is connected to another business.")
    c.fb_page_id, c.ig_account_id = page, ig
    if body.token.strip():
        c.fb_page_token = encrypt(body.token.strip())
    if not page and not ig:
        c.fb_page_token = ""
    return {"ok": True}


class MailboxIn(BaseModel):
    host: str = Field(default="", max_length=120)
    user: str = Field(default="", max_length=200)
    password: str = Field(default="", max_length=300)


@router.put("/settings/mailbox")
def save_mailbox(body: MailboxIn, me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    """The mailbox that gets portal lead emails. It is tested before it is saved."""
    c = db.get(Company, me.company.id)
    host = body.host.strip().lower()
    if not host:
        c.imap_host = c.imap_user = c.imap_password = ""
        return {"ok": True}
    if not all(ch.isalnum() or ch in ".-" for ch in host) or "." not in host or host.endswith((".local", ".internal")) or host == "localhost":
        raise HTTPException(status_code=422, detail="That is not a mail server name, e.g. imap.gmail.com.")
    password = body.password.strip() or None
    if password is None and not c.imap_password:
        raise HTTPException(status_code=422, detail="The mailbox password is needed.")
    import imaplib

    from ..security import decrypt

    try:
        box = imaplib.IMAP4_SSL(host, 993, timeout=15)
        box.login(body.user.strip(), password or decrypt(c.imap_password))
        box.logout()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=409, detail=f"Could not sign in to that mailbox: {str(exc)[:120]}") from exc
    c.imap_host, c.imap_user = host, body.user.strip()
    if password:
        c.imap_password = encrypt(password)
    return {"ok": True}


demo_site_reads = Limiter(2, 24 * 60 * 60)   # a demo may read a website twice a day


class WebsiteIn(BaseModel):
    url: str = Field(min_length=4, max_length=300)


@router.post("/settings/website")
def read_website(body: WebsiteIn, me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    """Fill the list, hours and facts from the business's own website."""
    from .. import site_import

    c = db.get(Company, me.company.id)
    if c.is_demo and not demo_site_reads.ok(str(c.id)):
        raise HTTPException(status_code=429, detail=plans.limit_note())
    try:
        out = site_import.read_into(db, c, body.url)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail="The website could not be read just now. Try again.") from exc
    c.website = c.website or body.url
    return {"ok": True, **out}


# ------------------------------------------------------------------ automations

class StepIn(BaseModel):
    hours: float = Field(ge=1, le=24 * 60)
    text: str = Field(min_length=2, max_length=900)
    template: str = Field(default="", max_length=80)


class AutomationIn(BaseModel):
    lead_reply_on: bool = True
    lead_text: str = Field(min_length=2, max_length=900)
    lead_template: str = Field(default="", max_length=80)
    lead_call: bool = False
    missed_on: bool = True
    missed_text: str = Field(min_length=2, max_length=900)
    missed_template: str = Field(default="", max_length=80)
    followups_on: bool = True
    followups: list[StepIn] = Field(default_factory=list, max_length=6)
    review_on: bool = False
    review_url: str = Field(default="", max_length=300)
    review_text: str = Field(min_length=2, max_length=900)
    review_template: str = Field(default="", max_length=80)
    recall_on: bool = True
    recall_text: str = Field(min_length=2, max_length=900)
    recall_template: str = Field(default="", max_length=80)
    payment_link: str = Field(default="", max_length=300)
    report_on: bool = True
    deposit_percent: int = Field(default=0, ge=0, le=100)
    alert_on: bool = True
    confirm_first: bool = False
    confirm_text: str = Field(default=automation.DEFAULTS["confirm_text"], min_length=2, max_length=900)
    decline_text: str = Field(default=automation.DEFAULTS["decline_text"], min_length=2, max_length=900)


@router.get("/automation")
def get_automation(me: Me = Depends(member)) -> dict:
    c = me.company
    return {"automation": automation.get(c), "whatsapp": whatsapp.connected(c), "mail": reports.mail_ready(),
            "can_call": bool(c.voice_from_number or settings().voice_from_number)}


@router.put("/automation")
def save_automation(body: AutomationIn, me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    c = db.get(Company, me.company.id)
    data = body.model_dump()
    for key in ("review_url", "payment_link"):
        if data[key] and not data[key].lower().startswith("https://"):
            raise HTTPException(status_code=422, detail="Links must start with https://")
    data["followups"] = sorted(data["followups"], key=lambda x: x["hours"])
    c.automation = data
    return {"ok": True}


# ------------------------------------------------------------------ results, sources, plan

@router.get("/results")
def get_results(days: int = 30, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    return reports.results(db, me.company, max(1, min(days, 365)))


@router.get("/sources")
def get_sources(days: int = 30, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    return reports.sources(db, me.company, max(1, min(days, 365)))


class SpendIn(BaseModel):
    key: str = Field(min_length=3, max_length=200)
    spend: int = Field(ge=0, le=10**9)


@router.put("/sources/spend")
def set_spend(body: SpendIn, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    row = db.scalar(select(AdCost).where(AdCost.company_id == me.company.id, AdCost.key == body.key))
    if row:
        row.spend = body.spend
    else:
        db.add(AdCost(company_id=me.company.id, key=body.key, spend=body.spend))
    return {"ok": True}


class SeenIn(BaseModel):
    page: str = Field(default="", max_length=30)
    plan: str = Field(default="", max_length=30)
    by: str = Field(default="", max_length=12)          # whatsapp | email


@router.post("/seen")
def seen(body: SeenIn, request: Request, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    """The dashboard says which page was opened. Kept only for demos, so the team knows what the business looked at."""
    by = {"whatsapp": " on WhatsApp", "email": " by email"}.get(body.by, "")
    if body.plan == "quick":
        trail.note(db, me.company, "plan", f"Pressed quick contact{by} on the Plan page", request, once=True)
    elif body.plan and body.plan in plans.PAID:
        trail.note(db, me.company, "plan", f"Asked for the {plans.PLANS[body.plan]['label']} plan{by}", request, once=True)
    elif body.page in trail.PAGES:
        trail.note(db, me.company, "page", f"Opened the page: {trail.PAGES[body.page]}", request, once=True)
    return {"ok": True}


@router.get("/plan")
def get_plan(me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    """The plans with their set-up and monthly price. A demo picks one with "Choose this plan"; the team then starts it."""
    from .. import clients

    links, c = settings().pay_links, me.company
    return {"plan": plans.state(db, c), "is_demo": bool(c.is_demo), "chosen": c.chosen_plan or "",
            "whatsapp": settings().contact_whatsapp, "bill": clients.bill_note(c),
            "plans": [{"key": k, **{x: plans.PLANS[k][x] for x in ("label", "call_minutes", "ai_replies", "users", "price", "setup")},
                       "features": plans.FEATURES[k], "pay_link": "" if c.is_demo else links.get(k, "")}
                      for k in plans.PAID], "currency": plans.CURRENCY, "contact_email": settings().contact_email}


class ChooseIn(BaseModel):
    plan: str = Field(max_length=20)


@router.post("/plan/choose")
def choose_plan(body: ChooseIn, request: Request, me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    """The business picked its package in the demo: our team is told and starts it once it is paid."""
    from .. import clients

    if body.plan not in plans.PAID:
        raise HTTPException(status_code=422, detail="Pick a plan.")
    c = db.get(Company, me.company.id)
    clients.choose(db, c, body.plan)
    trail.note(db, c, "plan", f"Chose the {plans.PLANS[body.plan]['label']} plan", request)
    return {"ok": True, "pay_link": settings().pay_links.get(body.plan, ""), "whatsapp": settings().contact_whatsapp}


# ------------------------------------------------------------------ campaigns

class CampaignIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    template: str = Field(default="", max_length=80)
    language: str = Field(default="en", max_length=10)
    segment: dict = {}
    channel: str = Field(default="whatsapp", max_length=10)
    subject: str = Field(default="", max_length=200)
    body: str = Field(default="", max_length=8000)
    when: str = Field(default="now", max_length=8)   # now | best


def _segment(raw: dict) -> dict:
    out = {k: str(raw[k])[:40] for k in ("stage", "lead_status", "source") if raw.get(k)}
    try:
        if int(raw.get("quiet_days") or 0) > 0:
            out["quiet_days"] = min(int(raw["quiet_days"]), 3650)
    except (TypeError, ValueError):
        pass
    if raw.get("visited"):
        out["visited"] = True
    return out


@router.get("/campaigns")
def get_campaigns(me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    rows = db.scalars(select(Broadcast).where(Broadcast.company_id == me.company.id).order_by(Broadcast.id.desc()).limit(100))
    return {"whatsapp": whatsapp.connected(me.company), "mail": reports.mail_ready(me.company),
            "campaigns": [{"id": b.id, "name": b.name, "template": b.template, "status": b.status, "total": b.total, "sent": b.sent,
                           "failed": b.failed, "at": iso(b.created_at), "channel": b.channel or "whatsapp", "subject": b.subject, "opens": b.opens or 0,
                           "send_at": iso(b.send_at)} for b in rows]}


@router.post("/campaigns/count")
def count_campaign(body: dict, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    return {"people": len(campaigns.audience(db, me.company, _segment(body), "email" if body.get("channel") == "email" else "whatsapp"))}


@router.post("/campaigns")
def start_campaign(body: CampaignIn, me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    if body.channel == "email":
        if not reports.mail_ready(me.company):
            raise HTTPException(status_code=409, detail="Email sending is not set up yet: add your email on the Integrations page.")
        if len(body.subject.strip()) < 2 or len(body.body.strip()) < 10:
            raise HTTPException(status_code=422, detail="Write a subject and a message.")
        from .. import prospects

        b = campaigns.start(db, me.company, body.name, "", "", _segment(body.segment), "email", body.subject.strip(), body.body.strip(),
                            prospects.best_time() if body.when == "best" else None)
        return {"ok": True, "id": b.id, "people": b.total, "send_at": iso(b.send_at)}
    if not body.template.strip():
        raise HTTPException(status_code=422, detail="Type the approved template name.")
    if not whatsapp.connected(me.company):
        raise HTTPException(status_code=409, detail="Connect WhatsApp first (Settings).")
    b = campaigns.start(db, me.company, body.name, body.template.strip(), body.language.strip(), _segment(body.segment))
    return {"ok": True, "id": b.id, "people": b.total}


@router.post("/campaigns/{campaign_id}/stop")
def stop_campaign(campaign_id: int, me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    b = _get(db, Broadcast, campaign_id, me.company)
    if b.status == "sending":
        b.status = "stopped"
    return {"ok": True}


@router.post("/bookings/{booking_id}/deposit/{to}")
def set_deposit(booking_id: int, to: str, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    if to not in {"paid", "requested", "none"}:
        raise HTTPException(status_code=404, detail="Unknown step.")
    a = _get(db, Appointment, booking_id, me.company)
    a.deposit_status = "" if to == "none" else to
    if to == "paid":
        crm.log(db, me.company.id, a.contact_id, "booking", f"Deposit paid for {a.what}.", me.user.id)
    return {"ok": True}


@router.post("/bookings/{booking_id}/approve/{to}")
def approve_booking(booking_id: int, to: str, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    """The owner's answer to a request the AI took: the AI then tells the customer."""
    if to not in {"yes", "no"}:
        raise HTTPException(status_code=404, detail="Unknown step.")
    a = _get(db, Appointment, booking_id, me.company)
    if a.approval != "waiting" or a.status != "booked":
        raise HTTPException(status_code=409, detail="This one is not waiting for an answer.")
    return {"ok": True, "told": automation.answer_request(db, me.company, a, to == "yes", me.user.id)}


# ------------------------------------------------------------------ the bell: what the AI and customers just did

NOTICE_KINDS = ("created", "booking", "call", "chat", "whatsapp", "task", "social")


@router.get("/notices")
def notices(after: int = 0, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    """New things nobody on the team did themselves. after = the last one this browser has seen."""
    rows = list(db.scalars(select(Activity).where(Activity.company_id == me.company.id, Activity.user_id.is_(None),
                                                  Activity.kind.in_(NOTICE_KINDS)).order_by(Activity.id.desc()).limit(15)))
    names = _names(db, [a.contact_id for a in rows])
    return {"last": rows[0].id if rows else 0, "new": sum(1 for a in rows if a.id > after) if after else 0,
            "items": [{"id": a.id, "kind": a.kind, "text": a.text, "contact_id": a.contact_id, "contact": names.get(a.contact_id or 0, ""),
                       "at": iso(a.created_at)} for a in rows]}


@router.post("/bookings/{booking_id}/receipt/send")
def send_receipt(booking_id: int, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    """Give the customer their receipt (or booking summary): WhatsApp, else their chat, else email."""
    a = _get(db, Appointment, booking_id, me.company)
    c = me.company
    contact = db.get(Contact, a.contact_id) if a.contact_id else None
    if contact is None:
        raise HTTPException(status_code=409, detail="This booking has no customer.")
    word = "receipt" if a.deposit_status == "paid" else "booking summary"
    link = settings().public_base_url + schedule.as_row(a, contact)["receipt"]
    text = automation.fill(f"Hi {{name}}, here is your {word} from {{business}}: {link}", c, contact)
    told = automation.tell(db, c, contact, text, task=False)
    if not told and contact.email and reports.mail_ready(c):
        try:
            if reports.send_mail([contact.email], f"Your {word} from {c.name}",
                                 f'<p style="font:15px/1.6 Arial,sans-serif;color:#12262b">{text.replace(link, f"<a href={chr(34)}{link}{chr(34)}>{link}</a>")}</p>', c):
                told = "email"
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=502, detail=f"The email was not sent: {str(exc)[:120]}") from exc
    if not told:
        raise HTTPException(status_code=409, detail="No WhatsApp, chat or email for this customer. Open the receipt and share the link yourself.")
    crm.log(db, c.id, contact.id, "note", f"The {word} was sent ({told}).", me.user.id)
    return {"ok": True, "told": told}


# ------------------------------------------------------------------ the Help box

help_ai = Limiter(30, 60 * 60)   # ready answers are free and unlimited; questions the AI answers, 30 an hour per business


class HelpIn(BaseModel):
    question: str = Field(min_length=2, max_length=400)


@router.get("/help")
def help_topics(me: Me = Depends(member)) -> dict:
    from .. import help as guide

    return {"topics": guide.topics()}


@router.post("/help")
def ask_help(body: HelpIn, me: Me = Depends(member)) -> dict:
    from .. import help as guide

    return guide.answer(me.company, body.question, use_ai=help_ai.ok(str(me.company.id)))
