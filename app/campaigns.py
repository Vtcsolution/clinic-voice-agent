"""WhatsApp campaigns: one approved template to a chosen group, sent a few at a time.

People who wrote STOP are never included. Each person is sent to once per campaign,
even if the server restarts halfway.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import automation, chat, crm, whatsapp
from .models import Broadcast, BroadcastSend, Company, Contact

PER_ROUND = 20


def audience(db: Session, company: Company, segment: dict) -> list[Contact]:
    where = [Contact.company_id == company.id, Contact.phone != "", Contact.no_marketing.is_(False)]
    for key, column in (("stage", Contact.stage), ("lead_status", Contact.lead_status), ("source", Contact.source)):
        if segment.get(key):
            where.append(column == segment[key])
    quiet = int(segment.get("quiet_days") or 0)
    if quiet:
        where.append(Contact.last_activity_at < datetime.now(timezone.utc) - timedelta(days=quiet))
    if segment.get("visited"):
        where.append(Contact.visits > 0)
    return list(db.scalars(select(Contact).where(*where).limit(5000)))


def start(db: Session, company: Company, name: str, template: str, language: str, segment: dict) -> Broadcast:
    people = audience(db, company, segment)
    b = Broadcast(company_id=company.id, name=name[:160], template=template, language=language or "en", segment=segment, total=len(people),
                  status="sending" if people else "done")
    db.add(b)
    db.flush()
    db.add_all(BroadcastSend(broadcast_id=b.id, contact_id=c.id) for c in people)
    return b


def run(db: Session) -> int:
    sent = 0
    for b in db.scalars(select(Broadcast).where(Broadcast.status == "sending")):
        company = db.get(Company, b.company_id)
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
