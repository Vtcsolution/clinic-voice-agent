"""The client side of the platform, run from one place.

- A demo picks its package, and one step makes it the client's real workspace (sample data gone).
- Connect: every place leads come from, with one code for any website and a "connected" status.
- The parent panel: every client's package, use and days left, never their customers or messages.
- Updates to clients (new features), and payment reminders before the paid-until day.
- Appearance: each business picks its own colours, sidebar, icons and menu names.
"""

from __future__ import annotations

import io
import re
import zipfile
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from . import demo, plans, schedule
from .config import settings
from .models import (Activity, Announcement, AnnouncementSeen, Appointment, Call, Company, Contact, Conversation, Message, Task, User)
from .security import aware

MONTH_DAYS = 30

# ------------------------------------------------------------------ going live


def choose(db: Session, c: Company, plan: str) -> None:
    """The demo business picked a package. The team sees it on the parent panel and is emailed."""
    c.chosen_plan, c.chosen_at = plan, datetime.now(timezone.utc)
    _tell_team(f"{c.name} chose the {plans.PLANS[plan]['label']} plan",
               f"<p>{c.name} ({c.city}) pressed <b>Choose {plans.PLANS[plan]['label']}</b> in their demo.</p>"
               f"<p>They can pay on their Plan page; the plan then starts by itself (PayPal), or you confirm a Payoneer or bank payment with one button.</p>")


def clear_samples(db: Session, c: Company) -> int:
    """The sample data a demo was filled with: everything made in the first minutes, plus the sample calls.
    What the business added itself later, and its services and prices, stay."""
    made = aware(c.created_at) or datetime.now(timezone.utc)
    cut = made + timedelta(minutes=5)
    gone = 0
    convs = [x for (x,) in db.execute(select(Conversation.id).where(Conversation.company_id == c.id, Conversation.created_at <= cut))]
    if convs:
        db.execute(delete(Message).where(Message.conversation_id.in_(convs)))
        gone += db.execute(delete(Conversation).where(Conversation.id.in_(convs))).rowcount or 0
    gone += db.execute(delete(Call).where(Call.company_id == c.id, (Call.call_id.like("demo-%")) | (Call.created_at <= cut))).rowcount or 0
    for model in (Appointment, Task, Activity):
        gone += db.execute(delete(model).where(model.company_id == c.id, model.created_at <= cut)).rowcount or 0
    gone += db.execute(delete(Contact).where(Contact.company_id == c.id, Contact.created_at <= cut)).rowcount or 0
    return gone


def go_live(db: Session, c: Company, plan: str, days: int = MONTH_DAYS, extend: bool = False, welcome: bool = True) -> dict:
    """The client paid: their demo becomes their workspace on this plan. Sample data goes, a welcome
    email with their sign-in link and the Connect page goes to the owner."""
    today = schedule.now(c).date()
    was_demo = bool(c.is_demo)
    start = c.paid_until if extend and c.paid_until and c.paid_until > today else today
    c.plan, c.paid_until, c.is_demo, c.active = plan, start + timedelta(days=days), False, True
    c.chosen_plan = ""
    if not c.live_at:
        c.live_at = datetime.now(timezone.utc)
    cleared = clear_samples(db, c) if was_demo else 0
    u = db.scalar(select(User).where(User.company_id == c.id, User.role == "owner").order_by(User.id))
    base = settings().public_base_url
    link = f"{base}/go/{demo.magic_link(db, u, 'invite', days=7)}" if u else ""
    if welcome and u and was_demo and "@" in u.email and not u.email.endswith(".demo"):
        _mail([u.email], f"Your {c.name} workspace is live",
              f"<p>Hi,</p><p>Your {plans.PLANS[plan]['label']} plan is on, paid until {c.paid_until:%d %B %Y}. The sample data is gone; "
              f"everything you see from now on is real.</p><p><b>One last step:</b> open <b>Connect</b> in your dashboard and add the code "
              f"to your website, or connect WhatsApp and Facebook. It takes two minutes.</p>"
              f'<p><a href="{link}">Open your dashboard</a> (this link signs you in, valid 7 days)</p>')
    return {"plan": plan, "paid_until": c.paid_until.isoformat(), "cleared": cleared, "link": link}


# ------------------------------------------------------------------ connect: where the leads come from

SOURCES = [
    # key, name, contact.source values that count, what it is
    ("website", "Your website", ("chat", "form"), "The chat bubble answers visitors, and every contact form on the site becomes a lead."),
    ("whatsapp", "WhatsApp Business", ("whatsapp",), "Messages to your WhatsApp number are answered by the AI and land in the Inbox."),
    ("facebook", "Facebook and Instagram", ("ad", "messenger", "instagram"), "Lead ad forms, Messenger and Instagram messages."),
    ("calls", "Phone calls", ("call",), "The AI answers your calls and calls new leads back."),
    ("email", "Lead emails", ("portal",), "Emails from portals and marketplaces become leads."),
    ("other", "Any other tool", (), "Zapier, Make, a booking system or your developer: they send leads to your lead address."),
]

PLATFORMS = [
    ("wordpress", "WordPress", ["Download the plugin below.", "In WordPress open Plugins, Add New, Upload Plugin, and pick the file.",
                                "Press Activate. That is all: the chat shows and forms are captured."]),
    ("shopify", "Shopify", ["In Shopify open Online Store, Themes, then the three dots, Edit code.", "Open layout/theme.liquid.",
                            "Paste the code just above </body> and press Save."]),
    ("wix", "Wix", ["Open Settings, Custom code (under Advanced).", "Add code, paste it, choose All pages and Body - end.", "Press Apply."]),
    ("squarespace", "Squarespace", ["Open Settings, Advanced, Code Injection.", "Paste the code in Footer and press Save."]),
    ("webflow", "Webflow", ["Open Site settings, Custom code.", "Paste the code in Footer code, save and publish."]),
    ("gtm", "Google Tag Manager", ["Add a new tag: Custom HTML.", "Paste the code, trigger: All Pages.", "Save and publish."]),
    ("custom", "Any other website", ["Send the code to your web developer.", "It goes once, just above </body>, on every page."]),
]


def snippet(c: Company) -> str:
    base = settings().public_base_url
    color = (c.theme or {}).get("brand") or ""
    extra = f' data-color="{color}"' if color else ""
    return f'<script src="{base}/widget.js" data-key="{c.chat_key}"{extra} async></script>'


def connect_state(db: Session, c: Company) -> dict:
    from . import channels, whatsapp

    since = datetime.now(timezone.utc) - timedelta(days=30)
    last = dict(db.execute(select(Contact.source, func.max(Contact.created_at)).where(Contact.company_id == c.id).group_by(Contact.source)).all())
    n30 = dict(db.execute(select(Contact.source, func.count()).where(Contact.company_id == c.id, Contact.created_at >= since).group_by(Contact.source)).all())
    if c.is_demo:   # a demo's sample leads are not a connection
        last, n30 = {}, {}
    set_up = {
        "website": bool(c.site_seen_at),
        "whatsapp": whatsapp.connected(c),
        "facebook": channels.meta_connected(c),
        "calls": bool(c.voice_from_number or settings().voice_from_number),
        "email": bool(c.imap_host and c.imap_user and c.imap_password),
        "other": False,
    }
    out = []
    for key, name, kinds, what in SOURCES:
        seen = [aware(last[k]) for k in kinds if last.get(k)]
        when = max(seen) if seen else None
        count = sum(n30.get(k, 0) for k in kinds)
        out.append({"key": key, "name": name, "what": what, "connected": set_up[key] or bool(when), "set_up": set_up[key],
                    "last_lead": when.isoformat() if when else None, "leads_30d": count})
    base = settings().public_base_url
    return {"sources": out, "snippet": snippet(c), "lead_address": f"{base}/leads/{c.chat_key}",
            "platforms": [{"key": k, "name": n, "steps": s} for k, n, s in PLATFORMS],
            "site_seen_at": aware(c.site_seen_at).isoformat() if c.site_seen_at else None, "website": c.website,
            "developer_note": developer_note(c)}


def developer_note(c: Company) -> str:
    base = settings().public_base_url
    return (f"Hi, please add this one line to our website, just above </body>, on every page:\n\n{snippet(c)}\n\n"
            f"It adds our AI chat and sends every contact form to our CRM. Nothing else is needed.\n\n"
            f"If you prefer to send leads from code: POST JSON with name, phone, email, message to {base}/leads/{c.chat_key}")


def site_check(c: Company) -> dict:
    """Is the code on their website? Read their home page and look for it."""
    from . import site_import

    if not c.website:
        return {"found": False, "why": "Add your website address in Settings first."}
    try:
        html = site_import.fetch(c.website)
    except Exception as exc:  # noqa: BLE001
        return {"found": False, "why": f"Your website could not be read ({str(exc)[:120]})."}
    if c.chat_key in html:
        c.site_seen_at = datetime.now(timezone.utc)
        return {"found": True, "why": "The code is on your website. The chat and form capture work."}
    return {"found": False, "why": "The code is not on your home page yet. Add it, publish, and check again."}


def wordpress_zip(c: Company) -> bytes:
    """A tiny WordPress plugin that puts the code on every page."""
    name = re.sub(r"[^a-z0-9]+", "-", c.name.lower()).strip("-")[:40] or "crm"
    php = f"""<?php
/*
Plugin Name: {settings().brand} AI chat and lead capture
Description: Adds the AI chat to every page and sends every contact form to your {settings().brand} CRM.
Version: 1.0
*/
if (!defined('ABSPATH')) exit;
add_action('wp_footer', function () {{
  echo '{snippet(c).replace("'", "&#39;")}';
}});
"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{name}-ai-chat/{name}-ai-chat.php", php)
    return buf.getvalue()


# ------------------------------------------------------------------ the parent panel

def _status(c: Company, key: str, days_left: int | None) -> str:
    if c.is_demo:
        return "demo"
    if not c.active:
        return "off"
    if key == "ended":
        return "ended"
    if key == "trial":
        return "trial"
    if days_left is not None and days_left < 0:
        return "overdue"
    if days_left is not None and days_left <= 7:
        return "due_soon"
    return "active"


def client_rows(db: Session) -> dict:
    """Every client: package, use this month and days left. Never their customers, messages or calls."""
    rows = list(db.scalars(select(Company).order_by(Company.is_demo, Company.name)))
    owners: dict[int, User] = {}
    for u in db.scalars(select(User).where(User.role == "owner").order_by(User.id)):
        owners.setdefault(u.company_id, u)
    out, money = [], 0
    for c in rows:
        key = plans.plan_key(c)
        p = plans.PLANS[key]
        used = plans.usage(db, c)
        today = schedule.now(c).date()
        days_left = (c.paid_until - today).days if c.paid_until and not c.is_demo else None
        if key == "trial":
            days_left = plans.state(db, c)["trial_days_left"]
        status = _status(c, key, days_left)
        if status in ("active", "due_soon") and key in plans.PAID:
            money += plans.PLANS[key]["price"]
        conn = connect_state(db, c)
        last = db.scalar(select(func.max(Activity.created_at)).where(Activity.company_id == c.id))
        u = owners.get(c.id)
        out.append({
            "id": c.id, "name": c.name, "niche": c.niche, "city": c.city, "is_demo": c.is_demo, "status": status,
            "plan": key, "plan_label": p["label"], "paid_until": c.paid_until.isoformat() if c.paid_until else None, "days_left": days_left,
            "call_minutes": used["call_minutes"], "call_limit": p["call_minutes"], "ai_replies": used["ai_replies"], "reply_limit": p["ai_replies"],
            "users": used["users"], "user_limit": p["users"],
            "chosen_plan": c.chosen_plan or "", "chosen_label": plans.PLANS[c.chosen_plan]["label"] if c.chosen_plan in plans.PLANS else "",
            "chosen_at": aware(c.chosen_at).isoformat() if c.chosen_at else None,
            "connected": [s["name"] for s in conn["sources"] if s["connected"]],
            "last_active": aware(last).isoformat() if last else None,
            "owner_email": u.email if u and not u.email.endswith(".demo") else "",
            "monthly": plans.PLANS[key]["price"] if key in plans.PAID else 0,
            "own_ai": (c.ai or {}).get("provider", "") if c.ai_key else "",
            "pending": (c.billing or {}).get("pending"),
            "last_paid": ((c.billing or {}).get("paid") or [None])[-1],
        })
    live = [r for r in out if not r["is_demo"]]
    return {"clients": out, "currency": plans.CURRENCY,
            "totals": {"live": sum(1 for r in live if r["status"] in ("active", "due_soon", "overdue")),
                       "monthly": money, "due_soon": sum(1 for r in live if r["status"] == "due_soon"),
                       "overdue": sum(1 for r in live if r["status"] == "overdue"),
                       "demos": sum(1 for r in out if r["is_demo"]), "chose": sum(1 for r in out if r["is_demo"] and r["chosen_plan"]),
                       "to_check": sum(1 for r in out if r["pending"])}}


# ------------------------------------------------------------------ updates to clients

def audience(db: Session, a: Announcement) -> list[Company]:
    want = set(a.plans or [])
    out = []
    for c in db.scalars(select(Company).where(Company.active.is_(True))):
        key = plans.plan_key(c)
        if c.is_demo and not a.to_demos:
            continue
        if want and key not in want and not (c.is_demo and a.to_demos):
            continue
        out.append(c)
    return out


def announce(db: Session, title: str, body: str, link: str, plan_keys: list[str], to_demos: bool, email: bool) -> dict:
    a = Announcement(title=title, body=body, link=link, plans=[p for p in plan_keys if p in plans.PLANS], to_demos=to_demos)
    db.add(a)
    db.flush()
    who = audience(db, a)
    sent = 0
    if email and mail_ready():
        owners = {u.company_id: u.email for u in db.scalars(select(User).where(User.role == "owner", User.active.is_(True)))}
        for c in who:
            to = owners.get(c.id, "")
            if to and "@" in to and not to.endswith(".demo"):
                more = f'<p><a href="{link}">Learn more</a></p>' if link else ""
                if _mail([to], f"New in your dashboard: {title}", f"<p>Hi {c.name},</p><p>{_html(body)}</p>{more}"):
                    sent += 1
    a.emailed = sent
    return {"id": a.id, "companies": len(who), "emailed": sent}


def updates_for(db: Session, c: Company) -> list[dict]:
    seen = {x for (x,) in db.execute(select(AnnouncementSeen.announcement_id).where(AnnouncementSeen.company_id == c.id))}
    key = plans.plan_key(c)
    out = []
    for a in db.scalars(select(Announcement).order_by(Announcement.id.desc()).limit(20)):
        if aware(a.created_at) and c.created_at and aware(a.created_at) < aware(c.created_at) - timedelta(days=60):
            continue   # old news for a new client
        if c.is_demo and not a.to_demos:
            continue
        if a.plans and key not in a.plans and not (c.is_demo and a.to_demos):
            continue
        out.append({"id": a.id, "title": a.title, "body": a.body, "link": a.link, "at": aware(a.created_at).isoformat(), "seen": a.id in seen})
    return out


def mark_seen(db: Session, c: Company, announcement_id: int) -> None:
    if db.scalar(select(AnnouncementSeen.id).where(AnnouncementSeen.company_id == c.id, AnnouncementSeen.announcement_id == announcement_id)) is None:
        db.add(AnnouncementSeen(company_id=c.id, announcement_id=announcement_id))


# ------------------------------------------------------------------ payment reminders

# days before the paid-until day (negative: after it) on which the owner is reminded
REMIND_ON = (7, 3, 1, 0, -1, -3)


def bill_note(c: Company, today: date | None = None) -> dict | None:
    """The band on the client's dashboard about paying, or None."""
    key = plans.plan_key(c)
    if c.is_demo or not c.paid_until or (key not in plans.PAID and key != "ended"):
        return None
    today = today or schedule.now(c).date()
    left = (c.paid_until - today).days
    if left > 7:
        return None
    label = plans.PLANS.get(c.plan, {}).get("label", "Your")
    if left < 0:
        text = f"Your {label} plan ended on {c.paid_until:%d %B}. The AI agents are paused until it is renewed."
    elif left == 0:
        text = f"Your {label} plan ends today. Renew to keep the AI agents working."
    else:
        text = f"Your {label} plan renews on {c.paid_until:%d %B} ({left} day{'s' if left != 1 else ''} left)."
    from . import billing

    link = f"{settings().public_base_url}/app#plan" if billing.any_method() else settings().pay_links.get(c.plan, "")
    return {"text": text, "days_left": left, "pay_link": link, "late": left < 0}


def send_reminders(db: Session, today: date | None = None) -> int:
    """Email the owner on the reminder days. Each reminder goes once per paid-until day."""
    if not mail_ready():
        return 0
    sent = 0
    for c in db.scalars(select(Company).where(Company.is_demo.is_(False), Company.active.is_(True), Company.paid_until.is_not(None))):
        if c.plan not in plans.PAID:
            continue
        day = today or schedule.now(c).date()
        left = (c.paid_until - day).days
        if left not in REMIND_ON:
            continue
        done = dict(c.billing or {})
        mark = f"{c.paid_until.isoformat()}:{left}"
        if mark in done.get("sent", []):
            continue
        u = db.scalar(select(User).where(User.company_id == c.id, User.role == "owner", User.active.is_(True)).order_by(User.id))
        note = bill_note(c, day)
        if u is None or note is None or "@" not in u.email or u.email.endswith(".demo"):
            continue
        pay = f'<p><a href="{note["pay_link"]}">Pay now</a></p>' if note["pay_link"] else \
            f"<p>Reply to this email or message us on WhatsApp +{settings().contact_whatsapp} to renew.</p>"
        if _mail([u.email], ("Your plan has ended" if note["late"] else "Your plan renews soon") + f": {c.name}", f"<p>Hi,</p><p>{note['text']}</p>{pay}"):
            done["sent"] = [*done.get("sent", [])[-30:], mark]
            c.billing = done
            sent += 1
    return sent


def _owner(db: Session, c: Company) -> User | None:
    u = db.scalar(select(User).where(User.company_id == c.id, User.role == "owner", User.active.is_(True)).order_by(User.id))
    return u if u and "@" in u.email and not u.email.endswith(".demo") else None


# ------------------------------------------------------------------ a new client who has not connected anything yet

NUDGE_DAYS = (2, 5, 10)


def nudge_connect(db: Session, now: datetime | None = None) -> int:
    """Days 2, 5 and 10 after going live, while nothing brings leads in yet: one email with the simple steps."""
    if not mail_ready():
        return 0
    now = now or datetime.now(timezone.utc)
    sent = 0
    for c in db.scalars(select(Company).where(Company.is_demo.is_(False), Company.active.is_(True), Company.live_at.is_not(None))):
        days = (now - aware(c.live_at)).days
        b = dict(c.billing or {})
        due = [d for d in NUDGE_DAYS if d <= days and d not in b.get("nudged", [])]
        if not due:
            continue
        b["nudged"] = sorted({*b.get("nudged", []), *due})
        c.billing = b
        st = connect_state(db, c)
        if any(x["connected"] for x in st["sources"] if x["key"] not in ("calls", "other")):
            continue
        u = _owner(db, c)
        if u is None:
            continue
        base = settings().public_base_url
        link = f"{base}/go/{demo.magic_link(db, u, 'invite', days=7)}"
        code = _html(st["snippet"])
        if _mail([u.email], f"One step left: connect {c.name} so your leads come in",
                 f"<p>Hi,</p><p>Your AI agents are ready, but no leads reach them yet. Pick one, it takes two minutes:</p><ul>"
                 f"<li><b>Your website:</b> add this one line just above &lt;/body&gt; (or send it to your web developer):<br>"
                 f"<code style=\"font-size:12px\">{code}</code><br>WordPress: download the plugin on the Connect page instead.</li>"
                 f"<li><b>WhatsApp or Facebook:</b> open Integrations, paste two values, press Test.</li></ul>"
                 f'<p><a href="{link}">Open your Connect page</a> (this link signs you in)</p>'
                 f"<p>Stuck? Reply to this email and we connect it for you.</p>"):
            sent += 1
    return sent


def renewed(db: Session, c: Company) -> None:
    """A thank-you with the new paid-until day."""
    u = db.scalar(select(User).where(User.company_id == c.id, User.role == "owner").order_by(User.id))
    if u and "@" in u.email and not u.email.endswith(".demo") and c.paid_until:
        _mail([u.email], f"Thank you: your {c.name} plan is renewed",
              f"<p>Hi,</p><p>Your {plans.PLANS.get(c.plan, {}).get('label', '')} plan is renewed until {c.paid_until:%d %B %Y}. Thank you.</p>")


# ------------------------------------------------------------------ appearance

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
SIDEBARS = ("dark", "light", "brand")
ICON_STYLES = ("line", "bold", "none")
DENSITIES = ("comfortable", "compact")
CORNERS = ("rounded", "square")
FONTS = ("Inter", "System", "Serif")
PAGE_KEYS = ("overview", "pipeline", "contacts", "inbox", "calls", "calendar", "tasks", "items", "reminders", "results", "sources",
             "campaigns", "social", "automation", "connect", "integrations", "ai", "team", "settings", "plan", "appearance")
ICON_NAMES = ("chart", "target", "send", "bolt", "card", "home", "board", "people", "chat", "phone", "calendar", "check", "tag", "bell",
              "team", "gear", "building", "plug", "mic", "note", "star", "brush", "share")


def clean_theme(raw: dict) -> dict:
    t: dict = {}
    for k in ("brand", "sidebar_color"):
        v = str(raw.get(k) or "").strip()
        if HEX.match(v):
            t[k] = v.lower()
    for k, allowed in (("sidebar", SIDEBARS), ("icons", ICON_STYLES), ("density", DENSITIES), ("corners", CORNERS), ("font", FONTS)):
        if raw.get(k) in allowed:
            t[k] = raw[k]
    logo = str(raw.get("logo") or "").strip()
    if logo.startswith("https://") and len(logo) <= 400 and not re.search(r"[\"'<>\s]", logo):
        t["logo"] = logo
    menu = {}
    for key, v in (raw.get("menu") or {}).items():
        if key not in PAGE_KEYS or not isinstance(v, dict):
            continue
        item = {}
        label = re.sub(r"[<>]", "", str(v.get("label") or "")).strip()[:30]
        if label:
            item["label"] = label
        if v.get("icon") in ICON_NAMES:
            item["icon"] = v["icon"]
        if v.get("hidden") is True and key not in ("settings", "appearance", "plan"):
            item["hidden"] = True
        if item:
            menu[key] = item
    if menu:
        t["menu"] = menu
    order = [k for k in (raw.get("order") or []) if k in PAGE_KEYS]
    if order:
        t["order"] = list(dict.fromkeys(order))
    return t


# ------------------------------------------------------------------ small helpers

def mail_ready() -> bool:
    from . import reports

    return reports.mail_ready()


def _mail(to: list[str], subject: str, html: str) -> bool:
    from . import reports

    if not reports.mail_ready():
        return False
    try:
        return bool(reports.send_mail(to, subject, f'<div style="font:15px/1.6 Arial,sans-serif;color:#12262b">{html}</div>'))
    except Exception:  # noqa: BLE001  a reminder can go next time
        return False


def _tell_team(subject: str, html: str) -> None:
    to = settings().contact_email
    if to:
        _mail([to], subject, html)


def _html(text: str) -> str:
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>")
