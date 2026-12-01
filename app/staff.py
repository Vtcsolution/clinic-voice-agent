"""The front desk's pages: overview, calls, calendar, follow-ups, reminders, settings.
Everything here needs the dashboard password.
"""

from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from . import booking
from .auth import staff
from .config import settings
from .db import connect

router = APIRouter(prefix="/api", dependencies=[Depends(staff)])
REMIND_HOURS = 24  # a visit's reminder is due this long before it


# ------------------------------------------------------------------ small helpers

def _visit(row) -> dict:
    v = dict(row)
    v["day_said"] = booking.day_said(booking.parse_day(v["day"]))
    v["time_said"] = booking.said(booking.parse_time(v["time"]))
    return v


def _visit_at(v) -> datetime:
    return datetime.combine(booking.parse_day(v["day"]), booking.parse_time(v["time"]))


def reminder_state(v, now: datetime) -> str:
    """confirmed | sent | due (inside the last day before the visit, nobody reminded) | scheduled."""
    if v["reminder_status"] in {"sent", "confirmed"}:
        return v["reminder_status"]
    return "due" if now >= _visit_at(v) - timedelta(hours=REMIND_HOURS) else "scheduled"


def reminder_text(v) -> str:
    s = settings()
    first = (v["patient_name"] or "there").split()[0]
    return (f"Hi {first}, this is {s.clinic_name}. A reminder of your visit on {booking.day_said(booking.parse_day(v['day']))} "
            f"at {booking.said(booking.parse_time(v['time']))}. Reply C to confirm, or call {s.clinic_phone} to change it.")


def _upcoming(con) -> list:
    clock = booking.now().replace(tzinfo=None)
    rows = con.execute("SELECT * FROM appointments WHERE status = 'booked' AND day >= ? ORDER BY day, time", (clock.date().isoformat(),)).fetchall()
    return [r for r in rows if _visit_at(r) > clock - timedelta(minutes=30)]


def _reminders(con) -> list[dict]:
    clock = booking.now().replace(tzinfo=None)
    out = []
    for r in _upcoming(con):
        v = _visit(r)
        v["state"] = reminder_state(r, clock)
        v["due_said"] = (_visit_at(r) - timedelta(hours=REMIND_HOURS)).strftime("%a %d %b, %I:%M %p")
        v["message"] = reminder_text(r)
        out.append(v)
    return out


def _on_clinic_day(iso: str | None, day: date) -> bool:
    """Is this UTC time on the given day, in the clinic's own time?"""
    try:
        return datetime.fromisoformat(iso).astimezone(booking.now().tzinfo).date() == day
    except (TypeError, ValueError):
        return False


# ------------------------------------------------------------------ overview

@router.get("/overview")
def overview() -> dict:
    today = booking.now().date()
    with connect() as con:
        calls = [dict(r) for r in con.execute("SELECT * FROM calls ORDER BY COALESCE(started_at, updated_at) DESC LIMIT 500")]
        open_followups = con.execute("SELECT COUNT(*) FROM followups WHERE status = 'open'").fetchone()[0]
        reminders = _reminders(con)
        upcoming = [_visit(r) for r in _upcoming(con)]
    today_calls = [c for c in calls if _on_clinic_day(c["started_at"], today)]
    return {
        "clinic": settings().clinic_name,
        "today_said": booking.day_said(today),
        "stats": {
            "calls_today": len(today_calls),
            "booked_today": sum(1 for c in today_calls if c["booked"]),
            "calls_total": len(calls),
            "booked_total": sum(1 for c in calls if c["booked"]),
            "followups_open": open_followups,
            "reminders_due": sum(1 for r in reminders if r["state"] == "due"),
        },
        "visits_today": [v for v in upcoming if v["day"] == today.isoformat()],
        "next_visits": [v for v in upcoming if v["day"] != today.isoformat()][:5],
        "recent_calls": calls[:5],
    }


# ------------------------------------------------------------------ calls

@router.get("/calls")
def calls(lead: str = "") -> dict:
    with connect() as con:
        rows = [dict(r) for r in con.execute("SELECT * FROM calls ORDER BY COALESCE(started_at, updated_at) DESC LIMIT 200")]
    count = {k: sum(1 for c in rows if c["lead_status"] == k) for k in ("hot", "follow_up", "cold")}
    return {"calls": [c for c in rows if not lead or c["lead_status"] == lead], "counts": {"all": len(rows), **count}}


# ------------------------------------------------------------------ calendar

@router.get("/calendar")
def calendar(start: str = "") -> dict:
    """One week, Monday to Saturday: every slot with its state, and the visit in it."""
    first = booking.parse_day(start) or booking.now().date()
    monday = first - timedelta(days=first.weekday())
    days = [monday + timedelta(days=i) for i in range(6)]
    clock = booking.now().replace(tzinfo=None)
    with connect() as con:
        rows = con.execute(
            "SELECT * FROM appointments WHERE status = 'booked' AND day BETWEEN ? AND ?", (days[0].isoformat(), days[-1].isoformat())
        ).fetchall()
    booked = {(r["day"], r["time"]): _visit(r) for r in rows}
    times = sorted({t for d in days for t in booking._all_slots(d)})
    out = []
    for d in days:
        mine = set(booking._all_slots(d))
        slots = []
        for t in times:
            key = (d.isoformat(), t.strftime("%H:%M"))
            if key in booked:
                state = "booked"
            elif t not in mine:
                state = "closed"
            elif datetime.combine(d, t) <= clock:
                state = "past"
            else:
                state = "open"
            slots.append({"time": key[1], "state": state, "visit": booked.get(key)})
        out.append({"day": d.isoformat(), "name": d.strftime("%a"), "number": d.day, "today": d == clock.date(), "slots": slots})
    return {
        "label": f"{days[0].strftime('%b')} {days[0].day} to {days[-1].strftime('%b')} {days[-1].day}, {days[-1].year}",
        "start": monday.isoformat(),
        "previous": (monday - timedelta(days=7)).isoformat(),
        "next": (monday + timedelta(days=7)).isoformat(),
        "times": [{"time": t.strftime("%H:%M"), "said": booking.said(t)} for t in times],
        "days": out,
        "visits": len(rows),
    }


class VisitIn(BaseModel):
    patient_name: str = Field(max_length=120)
    phone: str = Field(max_length=40)
    day: str
    time: str
    reason: str = Field(default="", max_length=300)
    new_patient: bool = False


@router.post("/appointments")
def add_visit(body: VisitIn) -> dict:
    made = booking.book_appointment(body.patient_name, body.phone, body.day, body.time, body.reason, body.new_patient)
    if not made["ok"]:
        raise HTTPException(status_code=409, detail=made["problem"])
    return made


@router.post("/appointments/{visit_id}/cancel")
def cancel_visit(visit_id: int) -> dict:
    with connect() as con:
        done = con.execute("UPDATE appointments SET status = 'cancelled' WHERE id = ? AND status = 'booked'", (visit_id,)).rowcount
    if not done:
        raise HTTPException(status_code=404, detail="That visit is not booked.")
    return {"ok": True}


# ------------------------------------------------------------------ follow-ups

class FollowUpIn(BaseModel):
    name: str = Field(max_length=120)
    phone: str = Field(default="", max_length=40)
    note: str = Field(max_length=500)


@router.get("/followups")
def followups() -> dict:
    with connect() as con:
        rows = [dict(r) for r in con.execute("SELECT * FROM followups ORDER BY status = 'done', COALESCE(done_at, created_at) DESC LIMIT 300")]
    return {"open": [r for r in rows if r["status"] == "open"], "done": [r for r in rows if r["status"] == "done"][:30]}


@router.post("/followups")
def add_followup(body: FollowUpIn) -> dict:
    if not body.name.strip() or not body.note.strip():
        raise HTTPException(status_code=422, detail="A name and a note are needed.")
    with connect() as con:
        con.execute("INSERT INTO followups (name, phone, note) VALUES (?,?,?)", (body.name.strip(), body.phone.strip(), body.note.strip()))
    return {"ok": True}


@router.post("/followups/{item_id}/{to}")
def set_followup(item_id: int, to: str) -> dict:
    if to not in {"done", "open"}:
        raise HTTPException(status_code=404, detail="Unknown step")
    with connect() as con:
        done = con.execute(
            "UPDATE followups SET status = ?, done_at = ? WHERE id = ?",
            (to, datetime.now(timezone.utc).isoformat(timespec="seconds") if to == "done" else None, item_id),
        ).rowcount
    if not done:
        raise HTTPException(status_code=404, detail="No such follow-up")
    return {"ok": True}


# ------------------------------------------------------------------ reminders

@router.get("/reminders")
def reminders() -> dict:
    with connect() as con:
        rows = _reminders(con)
    return {
        "auto": False,  # sending by text or call starts when a phone number is connected
        "hours_before": REMIND_HOURS,
        "due": [r for r in rows if r["state"] == "due"],
        "scheduled": [r for r in rows if r["state"] == "scheduled"],
        "done": [r for r in rows if r["state"] in {"sent", "confirmed"}],
    }


@router.post("/reminders/{visit_id}/{to}")
def set_reminder(visit_id: int, to: str) -> dict:
    """The front desk marks what they did: reminded the patient, or the patient confirmed."""
    if to not in {"sent", "confirmed", "reset"}:
        raise HTTPException(status_code=404, detail="Unknown step")
    with connect() as con:
        done = con.execute(
            "UPDATE appointments SET reminder_status = ?, reminder_at = datetime('now') WHERE id = ? AND status = 'booked'",
            ("" if to == "reset" else to, visit_id),
        ).rowcount
    if not done:
        raise HTTPException(status_code=404, detail="That visit is not booked.")
    return {"ok": True}


# ------------------------------------------------------------------ settings

@router.get("/settings")
def clinic_settings() -> dict:
    s = settings()
    return {
        "clinic": s.clinic_name, "phone": s.clinic_phone, "address": s.clinic_address, "timezone": s.clinic_timezone,
        "agent": s.agent_name, "hours": booking.HOURS_SAID, "visit_minutes": booking.SLOT_MINUTES,
        "connections": [
            {"name": "Voice receptionist", "on": bool(s.retell_agent_id), "note": "Answers calls from the demo page."},
            {"name": "Clinic phone number", "on": False, "note": "Not connected yet. Needed for real phone calls."},
            {"name": "Text and call reminders", "on": False, "note": "Start when a phone number is connected. Until then the front desk marks them by hand."},
            {"name": "Clinic booking system", "on": False, "note": "The demo uses its own calendar."},
        ],
    }
