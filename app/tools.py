"""What the AI agents can do, the same on a call, in the website chat and on WhatsApp.

Each tool has one definition (TOOLS) and one function (RUN). voice/spec.py turns
the definitions into the voice platform's format and chat.py into the chat model's.
"""

import re
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import crm, schedule
from .models import Company, Item
from .niches import Niche, niche


@dataclass
class Ctx:
    """Who the agent is talking to, and through what."""
    company: Company
    channel: str                    # call | chat | whatsapp
    call_id: str = ""
    known_phone: str = ""           # the caller's or WhatsApp number, when the channel tells us
    contact_ids: set[int] = field(default_factory=set)   # contacts this conversation touched


DAY = {"type": "string", "description": "The day as YYYY-MM-DD."}
TIME = {"type": "string", "description": "The time as HH:MM in 24 hour form, for example 14:30."}
PHONE = {"type": "string", "description": "The customer's phone number with country code if they gave one, digits only."}


def definitions(n: Niche) -> list[dict]:
    """[{name, description, properties, required, waiting}] for this niche."""
    b, bs, it, res = n.booking.lower(), n.bookings.lower(), n.item.lower(), n.resource.lower()
    fields = {f["key"]: {"type": "string", "description": f"{f['label']}{' (' + f['hint'] + ')' if f['hint'] else ''}"} for f in n.contact_fields}
    return [
        {"name": "search_items", "waiting": f"A short line that you are checking the {n.items.lower()}.",
         "description": f"Search the {n.items.lower()} the business offers, with prices. Call it before naming any {it} or price.",
         "properties": {"query": {"type": "string", "description": "What they asked for, in a few words, e.g. '2 bed Dubai Marina' or 'facial'."},
                        "max_price": {"type": "number", "description": "Optional: the most they want to pay, as a number."},
                        "purpose": {"type": "string", "description": "Optional: sale, rent or lease, when it matters."}},
         "required": ["query"]},
        {"name": "check_availability", "waiting": "A short line that you are checking the calendar.",
         "description": f"Get open times for a {b} on one day. Call it before offering any time.",
         "properties": {"day": DAY,
                        "part_of_day": {"type": "string", "description": "Optional: morning, afternoon or evening."},
                        "service": {"type": "string", "description": f"Optional: what the {b} is for, so the right length is used."},
                        "with_person": {"type": "string", "description": f"Optional: the {res} they asked for."}},
         "required": ["day"]},
        {"name": "book", "waiting": "A short line that you are booking it.",
         "description": f"Book a {b}. Call it only after the customer clearly said yes to the day, time and name.",
         "properties": {"name": {"type": "string", "description": "The customer's full name."}, "phone": PHONE, "day": DAY, "time": TIME,
                        "service": {"type": "string", "description": f"What the {b} is for, in a few words (the {it} if there is one)."},
                        "with_person": {"type": "string", "description": f"Optional: the {res} they asked for."},
                        "email": {"type": "string", "description": "Optional: their email."}},
         "required": ["name", "phone", "day", "time"]},
        {"name": "find_booking", "waiting": "A short line that you are looking it up.",
         "description": f"Find the customer's upcoming {bs} by the phone number they booked with.",
         "properties": {"phone": PHONE}, "required": ["phone"]},
        {"name": "cancel_booking", "waiting": "A short line that you are cancelling it.",
         "description": f"Cancel the customer's upcoming {b}. Only after they confirmed.",
         "properties": {"phone": PHONE, "day": {"type": "string", "description": "Optional: the day of the one to cancel, YYYY-MM-DD."}},
         "required": ["phone"]},
        {"name": "reschedule_booking", "waiting": "A short line that you are moving it.",
         "description": f"Move the customer's upcoming {b} to a new open time. Call check_availability first, and only after they confirmed.",
         "properties": {"phone": PHONE, "new_day": DAY, "new_time": TIME}, "required": ["phone", "new_day", "new_time"]},
        {"name": "save_lead", "waiting": "A short line that you are noting it down.",
         "description": ("Save what you learned about the customer for the team: call it once you have their name and phone, "
                         "and again when you learn more. Use it when they do not book now."),
         "properties": {"name": {"type": "string", "description": "Their name."}, "phone": PHONE,
                        "email": {"type": "string", "description": "Optional: their email."},
                        "interest": {"type": "string", "description": "What they want, in under 15 words."},
                        **fields},
         "required": ["name", "phone"]},
        {"name": "request_callback", "waiting": "A short line that you are passing it to the team.",
         "description": "Ask a person from the team to call the customer back: for questions you cannot answer, complaints, or when they ask for a person.",
         "properties": {"name": {"type": "string", "description": "Their name."}, "phone": PHONE,
                        "note": {"type": "string", "description": "What the team must do, in one sentence."},
                        "when": {"type": "string", "description": "Optional: when they want the call, in their words."}},
         "required": ["name", "phone", "note"]},
        {"name": "get_quote", "waiting": "A short line that you are working out the price.",
         "description": (f"Work out a total price and the deposit for a {it}: price times quantity (hours, nights, days or people). "
                         "Call it before saying any total or deposit. Never do the sum yourself."),
         "properties": {"item": {"type": "string", "description": f"The {it}, as search_items named it."},
                        "quantity": {"type": "number", "description": "How many hours, nights, days or people. 1 if it is a single price."}},
         "required": ["item"]},
        {"name": "send_payment_link", "waiting": "A short line that you are getting the payment link.",
         "description": "Get the business's online payment link, to pay a deposit or a booking. Use it only when the customer asks to pay or a deposit is needed.",
         "properties": {"phone": PHONE}, "required": []},
    ] + ([
        {"name": "check_rental", "waiting": "A short line that you are checking which cars are free.",
         "description": "For renting a car: check if a car is free between two dates, with the price. Call it before offering a rental.",
         "properties": {"car": {"type": "string", "description": "The car they want, or empty to list what is free."},
                        "from_day": DAY, "to_day": DAY}, "required": ["from_day", "to_day"]},
        {"name": "book_rental", "waiting": "A short line that you are booking the car.",
         "description": "Book a rental car for a range of days. Only after check_rental said it is free and the customer clearly said yes.",
         "properties": {"name": {"type": "string", "description": "The customer's full name."}, "phone": PHONE,
                        "car": {"type": "string", "description": "The car, as check_rental named it."}, "from_day": DAY, "to_day": DAY},
         "required": ["name", "phone", "car", "from_day", "to_day"]},
    ] if n.key == "cars" else [])


def _s(args: dict, key: str) -> str:
    v = args.get(key)
    return str(v).strip() if v is not None else ""


def _phone(ctx: Ctx, args: dict) -> str:
    return _s(args, "phone") or ctx.known_phone


def _seen(ctx: Ctx, db: Session, phone: str) -> None:
    c = crm.find_contact(db, ctx.company, phone)
    if c:
        ctx.contact_ids.add(c.id)


def _money(company: Company, it: Item) -> str:
    if not it.price:
        return "price on request"
    note = f" {it.price_note}" if it.price_note and it.price_note != "from" else ""
    start = "from " if it.price_note == "from" else ""
    return f"{start}{company.currency} {it.price:,}{note}"


def search_items(db: Session, ctx: Ctx, args: dict) -> dict:
    words = [w for w in re.findall(r"[a-z0-9]+", _s(args, "query").lower()) if len(w) > 1 and w not in {"the", "and", "for", "with", "in", "a"}]
    purpose = _s(args, "purpose").lower()
    try:
        cap = float(args.get("max_price") or 0)
    except (TypeError, ValueError):
        cap = 0
    scored = []
    for it in db.scalars(select(Item).where(Item.company_id == ctx.company.id, Item.active.is_(True))):
        d = it.details or {}
        hay = f"{it.title} {it.category} {' '.join(str(v) for v in d.values())}".lower()
        if purpose and d.get("purpose") and purpose[:3] not in str(d.get("purpose")).lower():
            continue
        if cap and it.price and it.price > cap:
            continue
        score = sum(1 for w in words if w in hay)
        if words and not score:
            continue
        scored.append((score, it))
    scored.sort(key=lambda x: -x[0])
    found = [{"title": it.title, "price": _money(ctx.company, it), "category": it.category,
              **({"minutes": it.minutes} if it.minutes else {}), **{k: v for k, v in (it.details or {}).items() if v}}
             for _, it in scored[:5]]
    if not found:
        return {"ok": False, "problem": "Nothing matches that. Say so, ask what else would work, and offer to have the team look for it.",
                "categories": sorted({it.category for it in db.scalars(select(Item).where(Item.company_id == ctx.company.id, Item.active.is_(True))) if it.category})}
    return {"ok": True, "results": found}


def check(db: Session, ctx: Ctx, args: dict) -> dict:
    return schedule.check_availability(db, ctx.company, _s(args, "day"), _s(args, "part_of_day"), _s(args, "service"), _s(args, "with_person"))


def book(db: Session, ctx: Ctx, args: dict) -> dict:
    phone = _phone(ctx, args)
    out = schedule.book(db, ctx.company, name=_s(args, "name"), phone=phone, day=_s(args, "day"), time_text=_s(args, "time"),
                        what=_s(args, "service"), resource=_s(args, "with_person"), email=_s(args, "email"),
                        source=ctx.channel, call_id=ctx.call_id)
    if out.get("ok"):
        _seen(ctx, db, phone)
    if out.get("waiting"):
        _alert_request(db, ctx, out)
    return out


def _alert_request(db: Session, ctx: Ctx, out: dict) -> None:
    from . import automation

    automation.alert_owner(db, ctx.company, f"Waiting for your OK: {out['say'].split('.')[0]}",
                           [out["say"].split(" This is a request")[0], "Open the dashboard and press Confirmed or Not available. The AI then tells the customer."])


def get_quote(db: Session, ctx: Ctx, args: dict) -> dict:
    return schedule.quote(db, ctx.company, _s(args, "item"), args.get("quantity") or 1)


def find(db: Session, ctx: Ctx, args: dict) -> dict:
    return schedule.find_booking(db, ctx.company, _phone(ctx, args))


def cancel(db: Session, ctx: Ctx, args: dict) -> dict:
    return schedule.cancel(db, ctx.company, _phone(ctx, args), _s(args, "day"), source=ctx.channel)


def move(db: Session, ctx: Ctx, args: dict) -> dict:
    return schedule.reschedule(db, ctx.company, _phone(ctx, args), _s(args, "new_day"), _s(args, "new_time"), source=ctx.channel, call_id=ctx.call_id)


def save_lead(db: Session, ctx: Ctx, args: dict) -> dict:
    phone = _phone(ctx, args)
    if len(crm.phone_norm(phone, ctx.company.country_code)) < 8:
        return {"ok": False, "problem": "I need their phone number to save them. Ask for it."}
    keys = {f["key"] for f in niche(ctx.company.niche).contact_fields}
    c = crm.upsert_contact(db, ctx.company, name=_s(args, "name"), phone=phone, email=_s(args, "email"), source=ctx.channel,
                           interest=_s(args, "interest"), details={k: _s(args, k) for k in keys if _s(args, k)})
    if not c.lead_status:
        c.lead_status = "follow_up"
    ctx.contact_ids.add(c.id)
    return {"ok": True, "say": "Saved for the team."}


def callback(db: Session, ctx: Ctx, args: dict) -> dict:
    phone = _phone(ctx, args)
    if len(crm.phone_norm(phone, ctx.company.country_code)) < 8:
        return {"ok": False, "problem": "I need their phone number for the call back. Ask for it."}
    c = crm.upsert_contact(db, ctx.company, name=_s(args, "name"), phone=phone, source=ctx.channel)
    c.lead_status = c.lead_status if c.lead_status == "hot" else "follow_up"
    when = _s(args, "when")
    crm.add_task(db, ctx.company, f"Call back: {_s(args, 'note')}{' (' + when + ')' if when else ''}", contact_id=c.id, source=ctx.channel)
    ctx.contact_ids.add(c.id)
    from . import automation

    automation.alert_owner(db, ctx.company, f"Call back wanted: {c.name or phone}",
                           [f"{c.name or 'Someone'} ({phone}) asked for a call back{' ' + when if when else ''}.", _s(args, "note")])
    return {"ok": True, "say": "The team will call them back."}


def payment(db: Session, ctx: Ctx, args: dict) -> dict:
    from . import automation
    from .models import Appointment

    link = automation.get(ctx.company)["payment_link"]
    if not link:
        return {"ok": False, "problem": "There is no online payment. Say the team will arrange the payment, and note it with request_callback."}
    contact = crm.find_contact(db, ctx.company, _phone(ctx, args))
    if contact:
        today = schedule.now(ctx.company).date()
        row = db.scalar(select(Appointment).where(Appointment.contact_id == contact.id, Appointment.status == "booked", Appointment.day >= today)
                        .order_by(Appointment.day))
        if row is not None and not row.deposit_status:
            row.deposit_status = "requested"
        crm.log(db, ctx.company.id, contact.id, "note", "The payment link was given.")
    if ctx.channel == "call":
        if contact:
            sent, _ = automation.reach(db, ctx.company, contact, f"Here is the payment link for {ctx.company.name}: {link}")
            if sent:
                return {"ok": True, "say": "Sent the payment link to their WhatsApp."}
        return {"ok": False, "problem": "I could not send the link by message. Say the team will send it shortly, and note it with request_callback."}
    return {"ok": True, "link": link, "say": "Give them this link to pay."}


def rental_check(db: Session, ctx: Ctx, args: dict) -> dict:
    return schedule.check_rental(db, ctx.company, _s(args, "car"), _s(args, "from_day"), _s(args, "to_day"))


def rental_book(db: Session, ctx: Ctx, args: dict) -> dict:
    phone = _phone(ctx, args)
    out = schedule.book_rental(db, ctx.company, name=_s(args, "name"), phone=phone, car=_s(args, "car"), from_day=_s(args, "from_day"),
                               to_day=_s(args, "to_day"), source=ctx.channel, call_id=ctx.call_id)
    if out.get("ok"):
        _seen(ctx, db, phone)
    if out.get("waiting"):
        _alert_request(db, ctx, out)
    return out


RUN = {
    "get_quote": get_quote,
    "send_payment_link": payment,
    "check_rental": rental_check,
    "book_rental": rental_book,
    "search_items": search_items,
    "check_availability": check,
    "book": book,
    "find_booking": find,
    "cancel_booking": cancel,
    "reschedule_booking": move,
    "save_lead": save_lead,
    "request_callback": callback,
}


def run(db: Session, ctx: Ctx, name: str, args: dict) -> dict:
    fn = RUN.get(name)
    if fn is None:
        return {"ok": False, "problem": "No such tool."}
    try:
        with db.begin_nested():
            return fn(db, ctx, args if isinstance(args, dict) else {})
    except Exception:  # noqa: BLE001 - the customer is waiting: give the agent words, not a stack trace
        return {"ok": False, "problem": "The system did not answer. Take their name and number and say the team will get back to them."}
