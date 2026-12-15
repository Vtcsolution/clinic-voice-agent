"""Each company's calendar: open times, booking, finding, cancelling and moving.

Answers are plain dicts the AI agents read: data plus short words they can say
("say") or a reason it did not work ("problem"). The same functions serve the
voice agent, the chat agent, WhatsApp and the dashboard.
"""

import re
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import crm
from .models import Appointment, Company, Contact, Item
from .niches import niche
from .security import signed

BOOK_AHEAD_DAYS = 60
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


# ------------------------------------------------------------------ time words

def now(company: Company) -> datetime:
    return datetime.now(ZoneInfo(company.timezone or "Asia/Dubai"))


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
    """'10 AM', '4:30 PM': the way people say it."""
    return datetime.combine(date.today(), t).strftime("%I %p" if t.minute == 0 else "%I:%M %p").lstrip("0")


def day_said(d: date) -> str:
    return f"{d.strftime('%A')} {d.day} {d.strftime('%B')}"


def _mins(t: time) -> int:
    return t.hour * 60 + t.minute


def _t(m: int) -> time:
    return time(m // 60, m % 60)


def spans(company: Company, d: date) -> list[tuple[int, int]]:
    """Opening spans of a day, in minutes from midnight."""
    out = []
    for start, end in (company.hours or {}).get(str(d.weekday()), []):
        a, b = parse_time(start), parse_time(end)
        if a and b and _mins(b) > _mins(a):
            out.append((_mins(a), _mins(b)))
    return out


def hours_said(company: Company) -> str:
    """'Monday to Saturday 9 AM to 7 PM; Sunday closed', from the company's hours."""
    def words(day: str) -> str:
        s = (company.hours or {}).get(day) or []
        return ", ".join(f"{said(parse_time(a))} to {said(parse_time(b))}" for a, b in s) if s else "closed"
    groups: list[list] = []
    for i in range(7):
        w = words(str(i))
        if groups and groups[-1][2] == w:
            groups[-1][1] = i
        else:
            groups.append([i, i, w])
    parts = []
    for a, b, w in groups:
        days = DAY_NAMES[a] if a == b else f"{DAY_NAMES[a]} to {DAY_NAMES[b]}"
        parts.append(f"{days} {w}")
    return "; ".join(parts)


# ------------------------------------------------------------------ who and how long

def resources(company: Company) -> list[str]:
    return [r for r in (company.resources or []) if r] or [""]


def match_resource(company: Company, wanted: str) -> str | None:
    """'Dr Sara' -> 'Dr. Sara Khan (General)'. None if nobody matches."""
    words = [w for w in re.findall(r"[a-z]+", (wanted or "").lower()) if w not in {"dr", "doctor", "with", "the", "mr", "ms", "mrs"}]
    if not words:
        return None
    for r in resources(company):
        low = r.lower()
        if all(w in low for w in words):
            return r
    for r in resources(company):
        if any(w in r.lower() for w in words if len(w) > 2):
            return r
    return None


def find_item(db: Session, company: Company, text: str) -> Item | None:
    words = [w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(w) > 2]
    if not words:
        return None
    best, score = None, 0
    for it in db.scalars(select(Item).where(Item.company_id == company.id, Item.active.is_(True))):
        hay = f"{it.title} {it.category} {' '.join(str(v) for v in (it.details or {}).values())}".lower()
        s = sum(1 for w in words if w in hay)
        if s > score:
            best, score = it, s
    return best


def length_for(db: Session, company: Company, what: str, minutes: int = 0) -> tuple[int, Item | None]:
    item = find_item(db, company, what) if what else None
    m = minutes or (item.minutes if item and item.minutes else 0) or company.slot_minutes or 30
    step = company.slot_minutes or 30
    return max(step, -(-m // step) * step), item


# ------------------------------------------------------------------ open times

def _busy(db: Session, company: Company, d: date, skip_id: int | None = None) -> dict[str, list[tuple[int, int]]]:
    out: dict[str, list[tuple[int, int]]] = {}
    for a in db.scalars(select(Appointment).where(Appointment.company_id == company.id, Appointment.day == d, Appointment.status == "booked")):
        if a.id == skip_id:
            continue
        t = parse_time(a.time)
        if t:
            out.setdefault(a.resource, []).append((_mins(t), _mins(t) + (a.minutes or company.slot_minutes)))
    return out


def _free(busy: list[tuple[int, int]], start: int, end: int) -> bool:
    return all(end <= a or start >= b for a, b in busy)


def open_times(db: Session, company: Company, d: date, minutes: int, resource: str | None = None,
               skip_id: int | None = None) -> list[tuple[time, list[str]]]:
    """Every start time on the grid where the visit fits, with who is free then."""
    step = company.slot_minutes or 30
    busy = _busy(db, company, d, skip_id)
    who = [resource] if resource is not None else resources(company)
    clock = now(company)
    soonest = _mins(clock.time()) + 30 if d == clock.date() else -1
    out = []
    for a, b in spans(company, d):
        m = a
        while m + minutes <= b:
            if m > soonest:
                free = [r for r in who if _free(busy.get(r, []), m, m + minutes)]
                if free:
                    out.append((_t(m), free))
            m += step
    return out


def why_not_day(company: Company, d: date | None) -> str | None:
    if d is None:
        return "I did not get the date. Ask for the day again and send it as YYYY-MM-DD."
    today = now(company).date()
    if d < today:
        return f"That day is in the past. Today is {day_said(today)}."
    if d > today + timedelta(days=BOOK_AHEAD_DAYS):
        return f"Bookings open up to {BOOK_AHEAD_DAYS} days ahead."
    if not spans(company, d):
        return f"We are closed that day. Hours: {hours_said(company)}."
    return None


def _pick(times: list) -> list:
    step = max(1, len(times) // 4)
    return times[::step][:4]


def check_availability(db: Session, company: Company, day: str, part_of_day: str = "", what: str = "", resource: str = "") -> dict:
    d = parse_day(day)
    problem = why_not_day(company, d)
    if problem:
        return {"ok": False, "problem": problem}
    who = None
    if resource:
        who = match_resource(company, resource)
        if who is None:
            return {"ok": False, "problem": f"There is nobody called {resource}.", "people": resources(company)}
    minutes, item = length_for(db, company, what)
    found = open_times(db, company, d, minutes, who)
    part = (part_of_day or "").lower()
    if "morning" in part:
        found = [f for f in found if f[0] < time(12, 0)]
    elif "afternoon" in part:
        found = [f for f in found if time(12, 0) <= f[0] < time(17, 0)]
    elif "evening" in part:
        found = [f for f in found if f[0] >= time(17, 0)]
    if not found:
        for step in range(1, 15):
            later = d + timedelta(days=step)
            if why_not_day(company, later) is None and (more := open_times(db, company, later, minutes, who)):
                return {"ok": False, "problem": f"Nothing is open then on {day_said(d)}.", "next_open_day": later.isoformat(),
                        "next_open_day_said": day_said(later), "next_open_times": [said(t) for t, _ in more[:3]]}
        return {"ok": False, "problem": f"Nothing is open on {day_said(d)}."}
    offer = _pick(found)
    return {
        "ok": True, "day": d.isoformat(), "day_said": day_said(d), "minutes": minutes,
        "service": item.title if item else "",
        "open_times": [said(t) for t, _ in offer],
        "with": {said(t): [r for r in free if r] for t, free in offer} if resources(company) != [""] else {},
        "open_count": len(found),
    }


# ------------------------------------------------------------------ booking

def _row(a: Appointment, contact: Contact | None = None) -> dict:
    t = parse_time(a.time)
    return {"id": a.id, "day": a.day.isoformat(), "day_said": day_said(a.day), "time": a.time, "time_said": said(t) if t else a.time,
            "minutes": a.minutes, "what": a.what, "with": "" if a.resource.startswith("car:") else a.resource, "status": a.status,
            "name": contact.name if contact else "", "phone": crm.phone_said(contact.phone) if contact else "",
            "contact_id": a.contact_id, "reminder_status": a.reminder_status, "source": a.source,
            "end_day": a.end_day.isoformat() if a.end_day else None, "deposit": a.deposit_status, "approval": a.approval or "",
            "receipt": "/r/" + signed("receipt", a.id)}


def confirm_first(company: Company) -> bool:
    """Is a booking the AI takes only a request until the owner presses Confirmed?"""
    return bool((company.automation or {}).get("confirm_first", niche(company.niche).confirm_first))


ASK_FIRST = (" This is a request, NOT confirmed. Tell the customer: \"I'll check availability with our team and confirm shortly.\" "
             "Never say it is booked, confirmed or available.")


def _requested(db: Session, company: Company, contact: Contact) -> None:
    keys = crm.stage_keys(company)
    crm.advance(db, company, contact, "waiting" if "waiting" in keys else crm.booked_stage(company))


def book(db: Session, company: Company, *, name: str, phone: str, day: str, time_text: str, what: str = "", resource: str = "",
         minutes: int = 0, source: str = "manual", call_id: str = "", email: str = "", skip_id: int | None = None) -> dict:
    n = niche(company.niche)
    name = (name or "").strip()
    if len(name) < 2:
        return {"ok": False, "problem": "I need the full name first."}
    if len(crm.phone_norm(phone, company.country_code)) < 8:
        return {"ok": False, "problem": "I need a phone number to book. Ask for it and read it back."}
    d, t = parse_day(day), parse_time(time_text)
    problem = why_not_day(company, d)
    if problem:
        return {"ok": False, "problem": problem}
    if t is None:
        return {"ok": False, "problem": "I did not get the time. Send it as HH:MM, 24 hour."}
    who = None
    if resource:
        who = match_resource(company, resource)
        if who is None:
            return {"ok": False, "problem": f"There is nobody called {resource}.", "people": resources(company)}
    length, item = length_for(db, company, what, minutes)
    fits = {tt: free for tt, free in open_times(db, company, d, length, who, skip_id)}
    if t not in fits:
        again = check_availability(db, company, d.isoformat(), what=what, resource=resource)
        return {"ok": False, "problem": f"{said(t)} on {day_said(d)} is not open.", "open_times": again.get("open_times", [])}
    contact = crm.upsert_contact(db, company, name=name, phone=phone, email=email, source=source, interest=what)
    wait = source != "manual" and confirm_first(company)
    a = Appointment(company_id=company.id, contact_id=contact.id, item_id=item.id if item else None, resource=fits[t][0], day=d,
                    time=t.strftime("%H:%M"), minutes=length, what=(what or (item.title if item else n.booking))[:300],
                    source=source, call_id=call_id or "", approval="waiting" if wait else "")
    try:
        with db.begin_nested():
            db.add(a)
            db.flush()
    except IntegrityError:
        return {"ok": False, "problem": f"{said(t)} was just taken. Offer another time.",
                "open_times": check_availability(db, company, d.isoformat(), what=what).get("open_times", [])}
    if wait:
        _requested(db, company, contact)
    else:
        crm.advance(db, company, contact, crm.booked_stage(company))
    if contact.lead_status != "hot":
        contact.lead_status = "hot"
    if item and item.price and not contact.value:
        contact.value = item.price
    with_who = f" with {a.resource}" if a.resource else ""
    if wait:
        crm.log(db, company.id, contact.id, "booking", f"{n.booking} requested, waiting for your OK: {a.what}, {day_said(d)} at {said(t)}{with_who} (by {source}).")
        return {"ok": True, "booking_id": a.id, "waiting": True, "say": f"Request saved: {name}, {a.what}, {day_said(d)} at {said(t)}{with_who}." + ASK_FIRST}
    crm.log(db, company.id, contact.id, "booking", f"{n.booking} booked: {a.what}, {day_said(d)} at {said(t)}{with_who} (by {source}).")
    return {"ok": True, "booking_id": a.id, "say": f"Booked: {name}, {a.what}, {day_said(d)} at {said(t)}{with_who}."}


def upcoming(db: Session, company: Company, phone: str) -> list[Appointment]:
    contact = crm.find_contact(db, company, phone)
    if not contact:
        return []
    today = now(company).date()
    return list(db.scalars(select(Appointment).where(
        Appointment.company_id == company.id, Appointment.contact_id == contact.id, Appointment.status == "booked", Appointment.day >= today,
    ).order_by(Appointment.day, Appointment.time)))


def find_booking(db: Session, company: Company, phone: str) -> dict:
    rows = upcoming(db, company, phone)
    if not rows:
        return {"ok": False, "problem": "No upcoming booking under that phone number."}
    return {"ok": True, "bookings": [_row(a) for a in rows]}


def cancel(db: Session, company: Company, phone: str, day: str = "", source: str = "manual") -> dict:
    rows = upcoming(db, company, phone)
    d = parse_day(day)
    if d:
        rows = [a for a in rows if a.day == d]
    if not rows:
        return {"ok": False, "problem": "No upcoming booking under that phone number."}
    if len(rows) > 1:
        return {"ok": False, "problem": "There is more than one booking. Ask which day to cancel.", "bookings": [_row(a) for a in rows]}
    a = rows[0]
    a.status = "cancelled"
    crm.log(db, company.id, a.contact_id, "booking", f"Cancelled: {a.what}, {day_said(a.day)} at {a.time} (by {source}).")
    from . import automation

    automation.slot_freed(db, company, a)
    return {"ok": True, "say": f"Cancelled {a.what} on {day_said(a.day)} at {said(parse_time(a.time))}."}


def reschedule(db: Session, company: Company, phone: str, new_day: str, new_time: str, source: str = "manual", call_id: str = "") -> dict:
    """The new time is booked before the old one is let go: a failed move never loses the booking."""
    rows = upcoming(db, company, phone)
    if not rows:
        return {"ok": False, "problem": "No upcoming booking under that phone number."}
    if len(rows) > 1:
        return {"ok": False, "problem": "There is more than one booking. Cancel the one to move, then book the new time.",
                "bookings": [_row(a) for a in rows]}
    old = rows[0]
    contact = db.get(Contact, old.contact_id)
    made = book(db, company, name=contact.name if contact else "Client", phone=phone, day=new_day, time_text=new_time, what=old.what,
                resource=old.resource, minutes=old.minutes, source=source, call_id=call_id, skip_id=old.id)
    if not made["ok"]:
        return made
    old.status = "cancelled"
    return {"ok": True, "booking_id": made["booking_id"], "say": made["say"].replace("Booked", "Moved", 1)}


def as_row(a: Appointment, contact: Contact | None) -> dict:
    return _row(a, contact)


# ------------------------------------------------------------------ rentals: a car for a range of days

def _rental_days(company: Company, from_day: str, to_day: str) -> tuple[date | None, date | None, str | None]:
    a, b = parse_day(from_day), parse_day(to_day)
    if a is None or b is None:
        return None, None, "I did not get the dates. Send both as YYYY-MM-DD."
    today = now(company).date()
    if a < today:
        return None, None, f"The pick-up day is in the past. Today is {day_said(today)}."
    if b <= a:
        return None, None, "The return day must be after the pick-up day."
    if (b - a).days > 365:
        return None, None, "For more than a year, the team will make an offer. Take their details."
    return a, b, None


def rental_free(db: Session, item: Item, a: date, b: date) -> bool:
    return db.scalar(select(Appointment.id).where(Appointment.item_id == item.id, Appointment.status == "booked",
                                                  Appointment.end_day.is_not(None), Appointment.day < b, Appointment.end_day > a)) is None


def _rent_price(company: Company, item: Item, days: int) -> str:
    if not item.price:
        return "price on request"
    if "day" in (item.price_note or ""):
        return f"{company.currency} {item.price:,} per day, {company.currency} {item.price * days:,} for {days} days"
    return f"{company.currency} {item.price:,} {item.price_note}".strip()


def _rent_cars(db: Session, company: Company) -> list[Item]:
    return [i for i in db.scalars(select(Item).where(Item.company_id == company.id, Item.active.is_(True)))
            if "rent" in str((i.details or {}).get("purpose", "")).lower() or "day" in (i.price_note or "") or "month" in (i.price_note or "")]


def check_rental(db: Session, company: Company, car: str, from_day: str, to_day: str) -> dict:
    a, b, problem = _rental_days(company, from_day, to_day)
    if problem:
        return {"ok": False, "problem": problem}
    days = (b - a).days
    cars = _rent_cars(db, company)
    wanted = find_item(db, company, car) if car else None
    if wanted is not None and wanted not in cars:
        wanted = None
    free = [i for i in cars if rental_free(db, i, a, b)]
    if wanted is not None and wanted in free:
        return {"ok": True, "car": wanted.title, "days": days, "price": _rent_price(company, wanted, days),
                "from_said": day_said(a), "to_said": day_said(b)}
    others = [{"car": i.title, "price": _rent_price(company, i, days)} for i in free[:4]]
    if not others:
        return {"ok": False, "problem": "No rental car is free for those dates. Take their details so the team can look."}
    why = f"{wanted.title} is taken for those dates." if wanted else "Here is what is free for those dates."
    return {"ok": wanted is None, "problem" if wanted else "note": why, "free_cars": others, "days": days}


def book_rental(db: Session, company: Company, *, name: str, phone: str, car: str, from_day: str, to_day: str, source: str = "manual",
                call_id: str = "") -> dict:
    if len((name or "").strip()) < 2:
        return {"ok": False, "problem": "I need the full name first."}
    if len(crm.phone_norm(phone, company.country_code)) < 8:
        return {"ok": False, "problem": "I need a phone number to book. Ask for it and read it back."}
    a, b, problem = _rental_days(company, from_day, to_day)
    if problem:
        return {"ok": False, "problem": problem}
    item = find_item(db, company, car)
    if item is None or item not in _rent_cars(db, company):
        return {"ok": False, "problem": "I could not find that rental car. Call check_rental first."}
    if not rental_free(db, item, a, b):
        return {"ok": False, "problem": f"{item.title} is taken for those dates.", **{k: v for k, v in check_rental(db, company, "", from_day, to_day).items() if k == "free_cars"}}
    days = (b - a).days
    contact = crm.upsert_contact(db, company, name=name, phone=phone, source=source, interest=f"Rent {item.title}, {days} days")
    row = Appointment(company_id=company.id, contact_id=contact.id, item_id=item.id, resource=f"car:{item.id}", day=a, end_day=b, time="10:00",
                      minutes=company.slot_minutes or 60, what=f"Rental: {item.title}, {days} days, back {day_said(b)}", source=source, call_id=call_id or "",
                      approval="waiting" if source != "manual" and confirm_first(company) else "")
    try:
        with db.begin_nested():
            db.add(row)
            db.flush()
    except IntegrityError:
        return {"ok": False, "problem": f"{item.title} was just taken. Offer another car."}
    if row.approval:
        _requested(db, company, contact)
    else:
        crm.advance(db, company, contact, crm.booked_stage(company))
    contact.lead_status = "hot"
    if "day" in (item.price_note or ""):
        contact.value = item.price * days
    if row.approval:
        crm.log(db, company.id, contact.id, "booking", f"Rental requested, waiting for your OK: {item.title}, {day_said(a)} to {day_said(b)} (by {source}).")
        return {"ok": True, "booking_id": row.id, "waiting": True,
                "say": f"Request saved: {name}, {item.title} from {day_said(a)} to {day_said(b)}, {_rent_price(company, item, days)}." + ASK_FIRST}
    crm.log(db, company.id, contact.id, "booking", f"Rental booked: {item.title}, {day_said(a)} to {day_said(b)} (by {source}).")
    return {"ok": True, "booking_id": row.id, "say": f"Booked: {name}, {item.title} from {day_said(a)} to {day_said(b)}, {_rent_price(company, item, days)}. Pick-up at 10 AM."}


# ------------------------------------------------------------------ a price worked out by the system, never by the AI

def quote(db: Session, company: Company, what: str, quantity: float = 1) -> dict:
    """Price x quantity (hours, nights, days, people), and the deposit if the business asks for one."""
    item = find_item(db, company, what)
    if item is None:
        return {"ok": False, "problem": f"I could not find that {niche(company.niche).item.lower()}. Call search_items first."}
    if not item.price:
        return {"ok": False, "problem": f"{item.title} has no fixed price. Say the team will send the price, and note it with request_callback."}
    try:
        n = float(quantity or 1)
    except (TypeError, ValueError):
        n = 1.0
    n = max(1.0, min(n, 10000.0))
    note = (item.price_note or "").strip()
    low = re.search(r"\d+", str((item.details or {}).get("minimum", "")))
    if low and "hour" in note and n < int(low.group()):
        return {"ok": False, "problem": f"{item.title} is booked for at least {low.group()} hours. Ask if {low.group()} hours is fine."}
    total = round(item.price * n)
    cur = company.currency
    times = f"{n:g}"
    say = f"{item.title}: {cur} {item.price:,} {note} x {times} = {cur} {total:,}." if note and note != "from" else f"{item.title}: {cur} {total:,}."
    if note == "from":
        say = f"{item.title}: from {cur} {total:,}. The team confirms the final price."
    share = int((company.automation or {}).get("deposit_percent", niche(company.niche).deposit_percent) or 0)
    out = {"ok": True, "item": item.title, "total": total, "currency": cur}
    if 0 < share < 100:
        out["deposit"] = round(total * share / 100)
        say += f" Deposit to secure it: {share}% = {cur} {out['deposit']:,}; the rest is paid later."
    out["say"] = say + " Give these numbers as they are; do not change them."
    return out
