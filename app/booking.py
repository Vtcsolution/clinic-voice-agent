"""The clinic's calendar: open slots, booking, finding, cancelling and moving a visit.

This is the one file to change for a real clinic: keep the five functions and their
answers, and make them talk to the clinic's own booking system instead of SQLite.
Every answer is a plain dict the voice agent reads from, so it carries short words
the agent can say ("say" / "problem") as well as the data.
"""

import re
import sqlite3
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from .config import settings
from .db import connect

SLOT_MINUTES = 30
BOOK_AHEAD_DAYS = 60
# weekday (Monday = 0) -> the hours the clinic takes visits
HOURS: dict[int, list[tuple[time, time]]] = {
    0: [(time(8, 0), time(12, 0)), (time(13, 0), time(17, 0))],
    1: [(time(8, 0), time(12, 0)), (time(13, 0), time(17, 0))],
    2: [(time(8, 0), time(12, 0)), (time(13, 0), time(17, 0))],
    3: [(time(8, 0), time(12, 0)), (time(13, 0), time(17, 0))],
    4: [(time(8, 0), time(15, 0))],
    5: [(time(9, 0), time(13, 0))],
}
HOURS_SAID = "Monday to Thursday 8 AM to 5 PM, Friday 8 AM to 3 PM, Saturday 9 AM to 1 PM, closed Sunday"


def now() -> datetime:
    return datetime.now(ZoneInfo(settings().clinic_timezone))


def parse_day(text: str) -> date | None:
    try:
        return date.fromisoformat((text or "").strip()[:10])
    except ValueError:
        return None


def parse_time(text: str) -> time | None:
    """'14:30', '2:30 PM', '2pm' -> a time."""
    m = re.fullmatch(r"\s*(\d{1,2})(?::(\d{2}))?(?::\d{2})?\s*([ap])?\.?m?\.?\s*", (text or "").lower())
    if not m:
        return None
    hour, minute, half = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if half == "p" and hour < 12:
        hour += 12
    if half == "a" and hour == 12:
        hour = 0
    return time(hour, minute) if hour < 24 and minute < 60 else None


def said(t: time) -> str:
    return datetime.combine(date.today(), t).strftime("%I:%M %p").lstrip("0")


def day_said(d: date) -> str:
    return f"{d.strftime('%A, %B')} {d.day}"


def phone_key(text: str) -> str:
    """The last ten digits, so '+1 (555) 010-0199' and '5550100199' are one caller."""
    return re.sub(r"\D", "", text or "")[-10:]


def _all_slots(d: date) -> list[time]:
    out = []
    for start, end in HOURS.get(d.weekday(), []):
        at = datetime.combine(d, start)
        while at + timedelta(minutes=SLOT_MINUTES) <= datetime.combine(d, end):
            out.append(at.time())
            at += timedelta(minutes=SLOT_MINUTES)
    return out


def _why_not_day(d: date | None) -> str | None:
    if d is None:
        return "I did not get the date. Ask for the day again and send it as YYYY-MM-DD."
    today = now().date()
    if d < today:
        return f"That day is in the past. Today is {day_said(today)}."
    if d > today + timedelta(days=BOOK_AHEAD_DAYS):
        return f"We only book up to {BOOK_AHEAD_DAYS} days ahead."
    if d.weekday() not in HOURS:
        return f"The clinic is closed that day. Hours are {HOURS_SAID}."
    return None


def open_slots(d: date) -> list[time]:
    with connect() as con:
        taken = {r["time"] for r in con.execute("SELECT time FROM appointments WHERE day = ? AND status = 'booked'", (d.isoformat(),))}
    clock = now()
    return [
        t for t in _all_slots(d)
        if t.strftime("%H:%M") not in taken and (d > clock.date() or datetime.combine(d, t) > clock.replace(tzinfo=None) + timedelta(minutes=30))
    ]


def check_availability(day: str, part_of_day: str = "") -> dict:
    d = parse_day(day)
    problem = _why_not_day(d)
    if problem:
        return {"ok": False, "problem": problem}
    slots = open_slots(d)
    part = (part_of_day or "").lower()
    if "morning" in part:
        slots = [t for t in slots if t < time(12, 0)]
    elif "afternoon" in part or "evening" in part:
        slots = [t for t in slots if t >= time(12, 0)]
    if not slots:
        # look ahead, so the agent can offer the next open day at once
        for step in range(1, 15):
            later = d + timedelta(days=step)
            if _why_not_day(later) is None and (found := open_slots(later)):
                return {"ok": False, "problem": f"Nothing is open then on {day_said(d)}.",
                        "next_open_day": later.isoformat(), "next_open_day_said": day_said(later),
                        "next_open_times": [said(t) for t in found[:3]]}
        return {"ok": False, "problem": f"Nothing is open on {day_said(d)}."}
    # a few spread over the day is easier to hear than a long list
    step = max(1, len(slots) // 4)
    offer = slots[::step][:4]
    return {"ok": True, "day": d.isoformat(), "day_said": day_said(d), "open_times": [said(t) for t in offer], "open_count": len(slots)}


def book_appointment(patient_name: str, phone: str, day: str, time_text: str, reason: str = "", new_patient: bool = False, call_id: str | None = None) -> dict:
    name = (patient_name or "").strip()
    if len(name) < 2:
        return {"ok": False, "problem": "I need the patient's full name first."}
    if len(phone_key(phone)) < 7:
        return {"ok": False, "problem": "I need a phone number to book. Ask for it and read it back."}
    d, t = parse_day(day), parse_time(time_text)
    problem = _why_not_day(d)
    if problem:
        return {"ok": False, "problem": problem}
    if t is None:
        return {"ok": False, "problem": "I did not get the time. Send it as HH:MM, 24 hour."}
    if t not in open_slots(d):
        again = check_availability(d.isoformat())
        return {"ok": False, "problem": f"{said(t)} on {day_said(d)} is not open.", "open_times": again.get("open_times", [])}
    try:
        with connect() as con:
            cur = con.execute(
                "INSERT INTO appointments (patient_name, phone, day, time, reason, new_patient, call_id) VALUES (?,?,?,?,?,?,?)",
                (name[:120], phone_key(phone), d.isoformat(), t.strftime("%H:%M"), (reason or "")[:300], int(bool(new_patient)), call_id),
            )
            number = cur.lastrowid
    except sqlite3.IntegrityError:  # another caller took it in the same second
        return {"ok": False, "problem": f"{said(t)} was just taken. Offer another time.", "open_times": check_availability(d.isoformat()).get("open_times", [])}
    return {"ok": True, "appointment_id": number, "say": f"Booked: {name}, {day_said(d)} at {said(t)}."}


def _upcoming(con, phone: str):
    return con.execute(
        "SELECT * FROM appointments WHERE phone = ? AND status = 'booked' AND day >= ? ORDER BY day, time",
        (phone_key(phone), now().date().isoformat()),
    ).fetchall()


def _one(row) -> dict:
    d, t = parse_day(row["day"]), parse_time(row["time"])
    return {"appointment_id": row["id"], "patient_name": row["patient_name"], "day": row["day"], "day_said": day_said(d),
            "time_said": said(t), "reason": row["reason"]}


def find_appointment(phone: str) -> dict:
    with connect() as con:
        rows = _upcoming(con, phone)
    if not rows:
        return {"ok": False, "problem": "No upcoming visit is booked under that phone number."}
    return {"ok": True, "appointments": [_one(r) for r in rows]}


def cancel_appointment(phone: str, day: str = "") -> dict:
    with connect() as con:
        rows = _upcoming(con, phone)
        if day and parse_day(day):
            rows = [r for r in rows if r["day"] == parse_day(day).isoformat()]
        if not rows:
            return {"ok": False, "problem": "No upcoming visit is booked under that phone number."}
        if len(rows) > 1:
            return {"ok": False, "problem": "There is more than one visit. Ask which day to cancel.", "appointments": [_one(r) for r in rows]}
        con.execute("UPDATE appointments SET status = 'cancelled' WHERE id = ?", (rows[0]["id"],))
        gone = _one(rows[0])
    return {"ok": True, "say": f"Cancelled the visit on {gone['day_said']} at {gone['time_said']}."}


def reschedule_appointment(phone: str, new_day: str, new_time: str, call_id: str | None = None) -> dict:
    """Book the new time first, and only then let the old one go: a failed move never loses the visit."""
    with connect() as con:
        rows = _upcoming(con, phone)
    if not rows:
        return {"ok": False, "problem": "No upcoming visit is booked under that phone number."}
    if len(rows) > 1:
        return {"ok": False, "problem": "There is more than one visit. Cancel the one to move, then book the new time.", "appointments": [_one(r) for r in rows]}
    old = rows[0]
    made = book_appointment(old["patient_name"], old["phone"], new_day, new_time, old["reason"], bool(old["new_patient"]), call_id)
    if not made["ok"]:
        return made
    with connect() as con:
        con.execute("UPDATE appointments SET status = 'cancelled' WHERE id = ?", (old["id"],))
    return {"ok": True, "appointment_id": made["appointment_id"], "say": made["say"].replace("Booked", "Moved")}
