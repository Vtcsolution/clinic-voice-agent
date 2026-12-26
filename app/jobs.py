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
        Appointment.company_id == company.id, Appointment.status == "booked", Appointment.reminder_status == "", Appointment.approval != "waiting",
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


def run_automations() -> dict:
    """Follow-ups to quiet leads, review questions, invitations back, and campaigns."""
    from . import automation, campaigns

    with session() as db:
        out = {"followups": automation.run_followups(db)}
    with session() as db:
        out["reviews"] = automation.run_reviews(db)
    with session() as db:
        out["recalls"] = automation.run_recalls(db)
    with session() as db:
        out["campaign"] = campaigns.run(db)
    return out


def read_mailboxes() -> int:
    """Portal lead emails: each business's leads mailbox, one at a time, a broken one never stops the others."""
    from . import leads

    made = 0
    with session() as db:
        ids = list(db.scalars(select(Company.id).where(Company.active.is_(True), Company.imap_host != "", Company.imap_user != "")))
    for cid in ids:
        try:
            with session() as db:
                made += leads.read_mailbox(db, db.get(Company, cid))
        except Exception as exc:  # noqa: BLE001
            log.warning("mailbox of company %s could not be read: %s", cid, exc)
    return made


def send_queued_emails() -> int:
    """Pitches that were set to go at the best time."""
    from . import prospects

    with session() as db:
        return prospects.send_due(db)


def weekly_reports() -> int:
    from . import reports

    with session() as db:
        return reports.send_weekly(db)


def payment_reminders() -> int:
    from . import clients

    with session() as db:
        return clients.send_reminders(db)


def nudge_new_clients() -> int:
    from . import clients

    with session() as db:
        return clients.nudge_connect(db)


def paypal_orders() -> int:
    from . import billing

    with session() as db:
        return billing.check_open_orders(db)


def payments_to_check() -> int:
    """Once a day (09:00 server time) the team is reminded of Payoneer and bank payments that wait for the OK."""
    from datetime import datetime

    from . import billing, voice

    with session() as db:
        today = datetime.now().date().isoformat()
        if datetime.now().hour < 9 or voice.stored(db, "pay_remind_on") == today:
            return 0
        voice.store(db, "pay_remind_on", today)
        return billing.remind_team(db)


def social_posts() -> int:
    """Scheduled social posts whose time has come."""
    from . import social

    with session() as db:
        return social.publish_due(db)


def social_autopilot() -> int:
    from . import social

    with session() as db:
        return social.run_autopilot(db)


def social_stats() -> int:
    from . import social

    with session() as db:
        return social.refresh_stats(db)


def voice_agents() -> str:
    from . import voice

    return voice.auto_setup()


async def forever() -> None:
    tick = 0
    while True:
        for every, job in ((1, send_reminders), (1, run_automations), (2, read_mailboxes), (5, send_queued_emails), (10, weekly_reports), (60, payment_reminders),
                           (60, nudge_new_clients), (5, paypal_orders), (30, payments_to_check), (60, voice_agents),
                           (1, social_posts), (30, social_autopilot), (180, social_stats)):
            if tick % every:
                continue
            try:
                await asyncio.to_thread(job)
            except Exception:  # noqa: BLE001 - one bad round must not stop the loop
                log.exception("%s failed", job.__name__)
        tick += 1
        await asyncio.sleep(EVERY)
