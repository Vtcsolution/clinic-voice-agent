"""Work that runs by itself every minute: WhatsApp reminders the day before a booking."""

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from . import crm, schedule, whatsapp
from .db import session
from .models import Appointment, Company, Contact

log = logging.getLogger("jobs")
REMIND_BEFORE = timedelta(hours=24)
EVERY = 60


def due_reminders(db, company: Company) -> list[Appointment]:  # noqa: ANN001
    """Bookings starting within the next day that nobody has reminded yet (and not in the past)."""
    clock = schedule.now(company)
    rows = db.scalars(select(Appointment).where(
        Appointment.company_id == company.id, Appointment.status == "booked", Appointment.reminder_status == "",
        Appointment.day.between(clock.date(), (clock + REMIND_BEFORE).date())))
    out = []
    for a in rows:
        t = schedule.parse_time(a.time)
        if not t:
            continue
        at = datetime.combine(a.day, t, clock.tzinfo)
        if clock < at <= clock + REMIND_BEFORE:
            out.append(a)
    return out


def send_reminders() -> int:
    sent = 0
    with session() as db:
        companies = db.scalars(select(Company).where(Company.active.is_(True), Company.reminders_on.is_(True), Company.is_demo.is_(False),
                                                     Company.wa_reminder_template != "", Company.wa_phone_number_id != ""))
        for c in companies:
            for a in due_reminders(db, c):
                person = db.get(Contact, a.contact_id) if a.contact_id else None
                if person is None or not person.phone:
                    a.reminder_status = "failed"
                    continue
                t = schedule.parse_time(a.time)
                params = [person.name.split()[0] if person.name else "there", a.what or "booking",
                          schedule.day_said(a.day), schedule.said(t) if t else a.time, c.name]
                ok, why = whatsapp.send_template(c, person.phone, c.wa_reminder_template, c.wa_template_language, params)
                a.reminder_status = "sent" if ok else "failed"
                a.reminder_at = datetime.now(timezone.utc)
                crm.log(db, c.id, person.id, "whatsapp", "Reminder sent on WhatsApp." if ok else f"Reminder failed on WhatsApp: {why}")
                sent += ok
    return sent


async def forever() -> None:
    while True:
        try:
            await asyncio.to_thread(send_reminders)
        except Exception:  # noqa: BLE001 - one bad minute must not stop the loop
            log.exception("reminder round failed")
        await asyncio.sleep(EVERY)
