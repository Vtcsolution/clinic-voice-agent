"""What runs by itself for a business:

- a new lead (ad form, portal email, website form) gets a WhatsApp message at once, and a call if switched on
- a missed call gets a WhatsApp message
- a quiet lead gets follow-ups on day 1, 3 and 7, until they answer, book or say STOP
- after a visit: a "how was it?" question, good answers get the review link, bad ones go to the owner
- when it is time to come back (6 months since a cleaning), an invitation
- replies of YES (confirm), 1 to 5 (rating) and STOP are understood without the AI

Outside WhatsApp's 24-hour window only an approved template may be sent; inside it,
plain text. Every message has both: a text and an optional template name.
"""

import logging
import re
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import chat, crm, schedule, whatsapp
from .models import Appointment, Company, Contact, Conversation, Item, Message, utcnow
from .niches import niche
from .security import aware

log = logging.getLogger("automation")
QUIET = (9, 20)   # messages we start go out 9 AM to 8 PM, the business's time

DEFAULTS: dict = {
    "lead_reply_on": True,
    "lead_text": "Hi {name}, thank you for your enquiry with {business}. I'm {agent}, the assistant here. How can I help you?",
    "lead_template": "",
    "lead_call": False,
    "missed_on": True,
    "missed_text": "Hi {name}, sorry we missed your call at {business}. I'm {agent}, the assistant. How can I help you?",
    "missed_template": "",
    "followups_on": True,
    "followups": [
        {"hours": 24, "text": "Hi {name}, {agent} from {business} here. Are you still looking? I can answer any question or book you in.", "template": ""},
        {"hours": 72, "text": "Hi {name}, just checking in from {business}. Would a quick call or a visit help you decide?", "template": ""},
        {"hours": 168, "text": "Hi {name}, this is my last note from {business}. If you still need us, just reply here and I will help right away.", "template": ""},
    ],
    "review_on": False,
    "review_url": "",
    "review_text": "Hi {name}, thank you for choosing {business}. How was it, from 1 (poor) to 5 (great)? Just reply with a number.",
    "review_template": "",
    "recall_on": True,
    "recall_text": "Hi {name}, it's time for your next {what} at {business}. Shall I find you a time?",
    "recall_template": "",
    "payment_link": "",
    "report_on": True,
    "alert_on": True,
    "confirm_text": "Good news {name}, your {what} on {day} at {time} is confirmed. See you then.",
    "decline_text": "Sorry {name}, {what} on {day} at {time} is not available. Shall I look for another time for you?",
}
STOP_WORDS = {"stop", "unsubscribe", "remove me", "ايقاف", "إيقاف", "توقف", "الغاء", "إلغاء الاشتراك"}
YES_WORDS = {"yes", "y", "c", "confirm", "confirmed", "ok", "okay", "نعم", "اكيد", "أكيد", "تمام", "موافق", "تأكيد"}


def get(company: Company) -> dict:
    n = niche(company.niche)
    return {**DEFAULTS, "confirm_first": n.confirm_first, "deposit_percent": n.deposit_percent, **(company.automation or {})}


def fill(text: str, company: Company, contact: Contact | None, **more) -> str:  # noqa: ANN003
    first = (contact.name.split()[0] if contact and contact.name.strip() else "there")
    values = {"name": first, "business": company.name, "agent": company.agent_name, "what": "visit", **more}
    return re.sub(r"\{(\w+)\}", lambda m: str(values.get(m.group(1), m.group(0))), text or "")


def daytime(company: Company) -> bool:
    return QUIET[0] <= schedule.now(company).hour < QUIET[1]


# ------------------------------------------------------------------ sending

def reach(db: Session, company: Company, contact: Contact, text: str, template: str = "", params: list[str] | None = None) -> tuple[bool, str]:
    """Write to a contact on WhatsApp first: plain text inside the 24-hour window, the template outside it.

    (sent, why not). The message is kept in the inbox so the team and the AI see it.
    """
    if not contact.phone:
        return False, "no phone number"
    if not whatsapp.connected(company):
        return False, "WhatsApp is not connected"
    conv = chat.conversation(db, company, "whatsapp", contact.phone, contact.name)
    conv.contact_id = conv.contact_id or contact.id
    if whatsapp.can_write(conv):
        ok, ext = whatsapp.send_text(company, contact.phone, text)
    elif template:
        ok, ext = whatsapp.send_template(company, contact.phone, template, company.wa_template_language,
                                         params if params is not None else [fill("{name}", company, contact), company.name])
    else:
        return False, "no approved template for a first message"
    if not ok:
        return False, ext
    m = chat.add(db, conv, "ai", text, external_id=ext, status="sent")
    m.status = "sent"
    return True, ""


def tell(db: Session, company: Company, contact: Contact | None, text: str, task: bool = True) -> str:
    """Give a customer an answer where they are: WhatsApp, else their website chat, else a job for the team. Says which."""
    if contact is None:
        return ""
    if reach(db, company, contact, text)[0]:
        return "whatsapp"
    conv = db.scalar(select(Conversation).where(Conversation.company_id == company.id, Conversation.contact_id == contact.id,
                                                Conversation.channel == "web").order_by(Conversation.id.desc()))
    if conv is not None:
        chat.add(db, conv, "ai", text)
        return "chat"
    if not task:
        return ""
    crm.add_task(db, company, f"Tell {contact.name or 'the customer'}: {text}"[:500], contact_id=contact.id, source="ai")
    return "task"


def alert_owner(db: Session, company: Company, subject: str, lines: list[str]) -> int:
    """Email the owners at once (a request is waiting, a call back is wanted), so they know without the dashboard open."""
    import threading

    from . import reports
    from .config import settings
    from .models import User

    if not get(company).get("alert_on", True) or company.is_demo or not reports.mail_ready():
        return 0
    to = [u.email for u in db.scalars(select(User).where(User.company_id == company.id, User.role == "owner", User.active.is_(True))) if u.email]
    if not to:
        return 0
    esc = lambda x: str(x).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")  # noqa: E731
    html = "".join(f'<p style="font:15px/1.6 Arial,sans-serif;color:#12262b;margin:0 0 12px">{esc(x)}</p>' for x in lines)
    html += f'<p style="font:15px/1.6 Arial,sans-serif;margin:0"><a href="{settings().public_base_url}/app">Open the dashboard</a></p>'

    def go() -> None:
        try:
            reports.send_mail(to, subject[:200], html)
        except Exception as exc:  # noqa: BLE001 - an alert must never break a call or a chat
            log.warning("owner alert for company %s was not sent: %s", company.id, exc)

    threading.Thread(target=go, daemon=True).start()
    return len(to)


def answer_request(db: Session, company: Company, a: Appointment, yes: bool, user_id: int | None = None) -> str:
    """The owner pressed Confirmed or Not available on a request the AI took: the AI tells the customer."""
    contact = db.get(Contact, a.contact_id) if a.contact_id else None
    cfg = get(company)
    t = schedule.parse_time(a.time)
    words = {"what": a.what, "day": schedule.day_said(a.day), "time": schedule.said(t) if t else a.time}
    if yes:
        a.approval = "confirmed"
        text = fill(cfg["confirm_text"], company, contact, **words)
        if cfg["payment_link"] and a.deposit_status != "paid":
            a.deposit_status = "requested"
            text += f" To secure it, please pay the deposit here: {cfg['payment_link']}"
        if contact:
            crm.advance(db, company, contact, crm.booked_stage(company), user_id)
    else:
        a.approval, a.status = "declined", "cancelled"
        text = fill(cfg["decline_text"], company, contact, **words)
        slot_freed(db, company, a)
    crm.log(db, company.id, a.contact_id, "booking", f"{'Confirmed' if yes else 'Not available'}: {a.what}, {words['day']} at {words['time']}.", user_id)
    return tell(db, company, contact, text)


# ------------------------------------------------------------------ a new lead

def on_new_lead(db: Session, company: Company, contact: Contact, origin: str) -> None:
    """Answer a fresh lead within a minute, and start the follow-ups."""
    from . import plans, voice

    a = get(company)
    words = fill(a["lead_text"], company, contact)
    sent = False
    if a["lead_reply_on"]:
        sent, why = reach(db, company, contact, words, a["lead_template"])
        if sent:
            crm.log(db, company.id, contact.id, "whatsapp", f"Answered the new lead from {origin} on WhatsApp at once.")
    called = False
    if a["lead_call"] and plans.calls_ok(db, company) and voice.call_problem(db, company, contact) is None:
        try:
            voice.place_call(db, company, contact, f"They just sent an enquiry through {origin}"
                             f"{': ' + contact.interest if contact.interest else ''}. Thank them, find out what they need, and book them in.")
            called = True
        except RuntimeError as exc:
            log.warning("lead call failed: %s", exc)
    if not sent and not called:
        crm.add_task(db, company, f"New lead from {origin}: contact {contact.name or 'them'} now", contact_id=contact.id, source="auto",
                     ref=f"lead:{contact.id}")
    start_followups(company, contact)


def start_followups(company: Company, contact: Contact) -> None:
    a = get(company)
    steps = a["followups"] if a["followups_on"] else []
    if steps and contact.nurture_next_at is None and not contact.no_marketing:
        contact.nurture_step = 0
        contact.nurture_next_at = utcnow() + timedelta(hours=float(steps[0]["hours"]))


def customer_spoke(company: Company, contact: Contact | None) -> None:
    """They answered: the quiet-lead timer starts again from now."""
    if contact is None or contact.nurture_next_at is None:
        return
    steps = get(company)["followups"]
    if contact.nurture_step < len(steps):
        contact.nurture_next_at = utcnow() + timedelta(hours=float(steps[contact.nurture_step]["hours"]))


def _settled(db: Session, company: Company, contact: Contact) -> bool:
    """No more follow-ups: they booked, the deal is closed or lost, or they said stop."""
    keys = crm.stage_keys(company)
    if contact.no_marketing or contact.stage in keys[-2:]:
        return True
    today = schedule.now(company).date()
    return bool(db.scalar(select(Appointment.id).where(Appointment.contact_id == contact.id, Appointment.status == "booked", Appointment.day >= today)))


def run_followups(db: Session, limit: int = 40) -> int:
    sent = 0
    now = utcnow()
    for contact in db.scalars(select(Contact).where(Contact.nurture_next_at.is_not(None), Contact.nurture_next_at <= now).limit(limit)):
        company = db.get(Company, contact.company_id)
        a = get(company) if company and company.active else None
        steps = a["followups"] if a and a["followups_on"] else []
        if not steps or contact.nurture_step >= len(steps) or _settled(db, company, contact):
            contact.nurture_next_at = None
            continue
        if not daytime(company):
            continue
        step = steps[contact.nurture_step]
        ok, why = reach(db, company, contact, fill(step.get("text", ""), company, contact), step.get("template", ""))
        n = contact.nurture_step + 1
        if ok:
            sent += 1
            crm.log(db, company.id, contact.id, "whatsapp", f"Follow-up {n} of {len(steps)} sent by itself.")
        else:
            crm.add_task(db, company, f"Follow up with {contact.name or 'this lead'} (message {n} could not be sent: {why})", contact_id=contact.id,
                         source="auto", ref=f"nurture:{contact.id}:{n}")
        contact.nurture_step = n
        gap = float(steps[n]["hours"]) - float(step["hours"]) if n < len(steps) else 0
        contact.nurture_next_at = now + timedelta(hours=max(gap, 1)) if n < len(steps) else None
    return sent


# ------------------------------------------------------------------ missed calls

def missed_call(db: Session, company: Company, contact: Contact, outbound: bool) -> None:
    a = get(company)
    if not a["missed_on"]:
        return
    text = fill(a["missed_text"], company, contact)
    if outbound:
        text = fill("Hi {name}, {agent} from {business} here. I just tried to call you. When is a good time, or how can I help here?", company, contact)
    ok, _ = reach(db, company, contact, text, a["missed_template"])
    if ok:
        crm.log(db, company.id, contact.id, "whatsapp", "Missed call: a WhatsApp message was sent by itself.")
    elif not outbound:
        crm.add_task(db, company, f"Missed call from {contact.name or crm.phone_said(contact.phone)}: call back", contact_id=contact.id,
                     source="auto", ref=f"missed:{contact.id}:{utcnow().date()}")


# ------------------------------------------------------------------ after a visit

def visit_done(db: Session, company: Company, a: Appointment) -> None:
    """A booking was marked done: count the visit, plan the review question and the invitation back."""
    contact = db.get(Contact, a.contact_id) if a.contact_id else None
    if contact is None:
        return
    contact.visits += 1
    keys = crm.stage_keys(company)
    if "regular" in keys and contact.visits >= 3:
        crm.advance(db, company, contact, "regular")
    elif "visited" in keys:
        crm.advance(db, company, contact, "visited")
    auto = get(company)
    if auto["review_on"] and contact.review_state == "":
        a.review_at = utcnow() + timedelta(hours=2)
    item = db.get(Item, a.item_id) if a.item_id else None
    if auto["recall_on"] and item and item.recall_days:
        a.recall_at = utcnow() + timedelta(days=item.recall_days)


def run_reviews(db: Session, limit: int = 40) -> int:
    sent = 0
    for a in db.scalars(select(Appointment).where(Appointment.review_at.is_not(None), Appointment.review_at <= utcnow()).limit(limit)):
        company, contact = db.get(Company, a.company_id), db.get(Contact, a.contact_id) if a.contact_id else None
        if company and contact and not daytime(company):
            continue
        a.review_at = None
        auto = get(company) if company else {}
        if not (company and contact and auto.get("review_on") and contact.review_state == ""):
            continue
        ok, _ = reach(db, company, contact, fill(auto["review_text"], company, contact), auto["review_template"])
        if ok:
            contact.review_state = "asked"
            crm.log(db, company.id, contact.id, "whatsapp", "Asked how the visit was.")
            sent += 1
    return sent


def run_recalls(db: Session, limit: int = 40) -> int:
    sent = 0
    for a in db.scalars(select(Appointment).where(Appointment.recall_at.is_not(None), Appointment.recall_at <= utcnow()).limit(limit)):
        company, contact = db.get(Company, a.company_id), db.get(Contact, a.contact_id) if a.contact_id else None
        if company and contact and not daytime(company):
            continue
        a.recall_at = None
        if not (company and contact) or contact.no_marketing:
            continue
        today = schedule.now(company).date()
        if db.scalar(select(Appointment.id).where(Appointment.contact_id == contact.id, Appointment.status == "booked", Appointment.day >= today)):
            continue
        auto = get(company)
        ok, _ = reach(db, company, contact, fill(auto["recall_text"], company, contact, what=a.what or "visit"), auto["recall_template"],
                      [fill("{name}", company, contact), a.what or "visit", company.name])
        if ok:
            crm.log(db, company.id, contact.id, "whatsapp", f"Invited back for: {a.what}.")
            sent += 1
        else:
            crm.add_task(db, company, f"Invite {contact.name or 'them'} back for {a.what or 'a visit'}", contact_id=contact.id, source="auto",
                         ref=f"recall:{a.id}")
    return sent


# ------------------------------------------------------------------ replies understood without the AI

def quick_reply(db: Session, company: Company, conv: Conversation, text: str) -> str | None:
    """STOP, a 1 to 5 rating, or YES to a reminder. Returns our answer, or None to let the AI answer."""
    contact = db.get(Contact, conv.contact_id) if conv.contact_id else None
    if contact is None:
        return None
    word = re.sub(r"[.!،,\s]+$", "", (text or "").strip().lower())
    if word in STOP_WORDS:
        contact.no_marketing = True
        contact.nurture_next_at = None
        crm.log(db, company.id, contact.id, "note", "Wrote STOP: no more offers or follow-ups.")
        return "Done. You will not get offers or follow-ups from us. You can still message us any time."
    if contact.review_state == "asked" and word in {"1", "2", "3", "4", "5"}:
        contact.review_state, contact.rating = "done", int(word)
        crm.log(db, company.id, contact.id, "note", f"Rated the visit {word} out of 5.")
        if int(word) >= 4:
            url = get(company)["review_url"]
            return f"Thank you, that means a lot. Would you share it in a short review? {url}" if url else "Thank you, that means a lot to us."
        crm.add_task(db, company, f"Unhappy visit ({word}/5): call {contact.name or 'them'} today", contact_id=contact.id, source="auto",
                     ref=f"rating:{contact.id}")
        return "I'm sorry it was not what you expected. A manager will contact you personally."
    if word in YES_WORDS:
        today = schedule.now(company).date()
        a = db.scalar(select(Appointment).where(Appointment.contact_id == contact.id, Appointment.status == "booked", Appointment.day >= today,
                                                Appointment.reminder_status == "sent").order_by(Appointment.day, Appointment.time))
        if a is not None:
            a.reminder_status = "confirmed"
            t = schedule.parse_time(a.time)
            crm.log(db, company.id, contact.id, "booking", f"Confirmed by reply: {a.what}, {schedule.day_said(a.day)}.")
            return f"Thank you, you are confirmed for {schedule.day_said(a.day)} at {schedule.said(t) if t else a.time}. See you then."
    return None


def slot_freed(db: Session, company: Company, a: Appointment) -> None:
    """A booking in the next two days was cancelled: tell the team, so the slot can be offered."""
    clock = schedule.now(company)
    if a.day <= (clock + timedelta(days=2)).date() and a.day >= clock.date():
        t = schedule.parse_time(a.time)
        crm.add_task(db, company, f"A slot opened: {schedule.day_said(a.day)} at {schedule.said(t) if t else a.time}"
                     f"{' with ' + a.resource if a.resource and not a.resource.startswith('car:') else ''}. Offer it to someone waiting.",
                     source="auto", ref=f"freed:{a.id}")


def last_customer_message(db: Session, conv: Conversation) -> datetime | None:
    return aware(db.scalar(select(Message.created_at).where(Message.conversation_id == conv.id, Message.role == "customer").order_by(Message.id.desc())))



def respond(db: Session, company: Company, conv: Conversation):  # noqa: ANN201
    """Answer the newest customer message: a quick reply if it is YES / STOP / a rating, else the AI. Then deliver it."""
    from . import channels

    newest = db.scalar(select(Message).where(Message.conversation_id == conv.id, Message.role != "note").order_by(Message.id.desc()))
    if newest is None or newest.role != "customer":
        return None
    quick = quick_reply(db, company, conv, newest.text)
    msg = chat.add(db, conv, "ai", quick) if quick else chat.answer(db, company, conv)
    if msg is None:
        return None
    ok, ext = channels.deliver(company, conv, msg.text)
    if conv.channel != "web":
        msg.status = "sent" if ok else "failed"
        msg.external_id = ext if ok else ""
        if not ok:
            chat.add(db, conv, "note", f"The reply was not delivered: {ext}")
    return msg
