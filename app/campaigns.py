"""Campaigns: one WhatsApp template, or one email, to a chosen group, sent a few at a time.

People who wrote STOP are never included. Each person is sent to once per campaign,
even if the server restarts halfway.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import automation, chat, crm, whatsapp
from .security import aware, signed
from .models import Broadcast, BroadcastSend, Company, Contact

PER_ROUND = 20


def audience(db: Session, company: Company, segment: dict, channel: str = "whatsapp") -> list[Contact]:
    where = [Contact.company_id == company.id, (Contact.email if channel == "email" else Contact.phone) != "", Contact.no_marketing.is_(False)]
    for key, column in (("stage", Contact.stage), ("lead_status", Contact.lead_status), ("source", Contact.source)):
        if segment.get(key):
            where.append(column == segment[key])
    quiet = int(segment.get("quiet_days") or 0)
    if quiet:
        where.append(Contact.last_activity_at < datetime.now(timezone.utc) - timedelta(days=quiet))
    if segment.get("visited"):
        where.append(Contact.visits > 0)
    return list(db.scalars(select(Contact).where(*where).limit(5000)))


def start(db: Session, company: Company, name: str, template: str, language: str, segment: dict, channel: str = "whatsapp",
          subject: str = "", body: str = "", send_at: datetime | None = None) -> Broadcast:
    people = audience(db, company, segment, channel)
    b = Broadcast(company_id=company.id, name=name[:160], template=template, language=language or "en", segment=segment, total=len(people),
                  status="sending" if people else "done", channel=channel, subject=subject[:200], body=body, send_at=send_at)
    db.add(b)
    db.flush()
    db.add_all(BroadcastSend(broadcast_id=b.id, contact_id=c.id) for c in people)
    return b


def run(db: Session) -> int:
    sent = 0
    for b in db.scalars(select(Broadcast).where(Broadcast.status == "sending")):
        company = db.get(Company, b.company_id)
        if b.channel == "email":
            sent += _run_email(db, b, company)
            continue
        if company is None or not company.active or not whatsapp.connected(company):
            b.status = "stopped"
            continue
        if not automation.daytime(company):
            continue
        waiting = list(db.scalars(select(BroadcastSend).where(BroadcastSend.broadcast_id == b.id, BroadcastSend.status == "waiting").limit(PER_ROUND)))
        for s in waiting:
            contact = db.get(Contact, s.contact_id)
            if contact is None or contact.no_marketing or not contact.phone:
                s.status = "failed"
                b.failed += 1
                continue
            ok, ext = whatsapp.send_template(company, contact.phone, b.template, b.language, [automation.fill("{name}", company, contact), company.name])
            s.status = "sent" if ok else "failed"
            if ok:
                b.sent += 1
                sent += 1
                conv = chat.conversation(db, company, "whatsapp", contact.phone, contact.name)
                conv.contact_id = conv.contact_id or contact.id
                chat.add(db, conv, "ai", f"[Campaign: {b.name}]", external_id=ext, status="sent")
                crm.log(db, company.id, contact.id, "whatsapp", f"Campaign sent: {b.name}")
            else:
                b.failed += 1
        if len(waiting) < PER_ROUND:
            b.status = "done"
    return sent


def email_html(company: Company, contact: Contact, body: str, send_id: int) -> str:
    from .config import settings
    from .prospects import _esc

    text = automation.fill(body, company, contact)
    parts = "".join(f'<p style="font:15px/1.6 Arial,sans-serif;color:#12262b;margin:0 0 14px">{_esc(x).replace(chr(10), "<br>")}</p>'
                    for x in text.split("\n\n") if x.strip())
    foot = f'<p style="font:12px/1.5 Arial,sans-serif;color:#7b8a97;margin:18px 0 0">{_esc(company.name)}. Reply STOP and we will not email you again.</p>'
    return parts + foot + f'<img src="{settings().public_base_url}/oc/{signed("csend", send_id)}.gif" width="1" height="1" alt="" style="display:none">'


def _run_email(db: Session, b: Broadcast, company: Company | None) -> int:
    from . import reports

    if company is None or not company.active or not reports.mail_ready(company):
        b.status = "stopped"
        return 0
    if b.send_at and aware(b.send_at) > datetime.now(timezone.utc):
        return 0
    sent = 0
    waiting = list(db.scalars(select(BroadcastSend).where(BroadcastSend.broadcast_id == b.id, BroadcastSend.status == "waiting").limit(PER_ROUND)))
    for s in waiting:
        contact = db.get(Contact, s.contact_id)
        ok = False
        if contact is not None and not contact.no_marketing and contact.email:
            try:
                ok = reports.send_mail([contact.email], automation.fill(b.subject, company, contact), email_html(company, contact, b.body, s.id), company)
            except Exception:  # noqa: BLE001 - one bad address must not stop the rest
                ok = False
        s.status = "sent" if ok else "failed"
        if ok:
            b.sent += 1
            sent += 1
            crm.log(db, company.id, contact.id, "note", f"Email campaign sent: {b.name}")
        else:
            b.failed += 1
    if len(waiting) < PER_ROUND:
        b.status = "done"
    return sent


def opened(db: Session, send_id: int) -> None:
    """The tiny picture in a campaign email loaded: count the person once."""
    s = db.get(BroadcastSend, send_id)
    if s is None or s.opened or s.status != "sent":
        return
    s.opened = True
    b = db.get(Broadcast, s.broadcast_id)
    if b is not None:
        b.opens = (b.opens or 0) + 1
