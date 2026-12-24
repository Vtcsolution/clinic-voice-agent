"""Getting paid with no one pressing a button.

- PayPal: the client presses Pay, pays on PayPal, and is sent back here. The payment is taken (captured) at once and
  the plan starts or renews by itself. If they close the page before coming back, the open order is checked every
  few minutes and settled the same way. Nothing here trusts the browser: the order is read from PayPal.
- Payoneer and bank transfer: these cannot be checked by software. The client presses "I paid", types the reference,
  and the plan starts at once for a few days. Our team gets one Confirm button; confirmed, the month is completed.
- The first payment is the set-up fee plus the first month; after that, the monthly price.
"""

from __future__ import annotations

import base64
import logging
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import clients, plans, schedule
from .config import settings
from .models import Company

log = logging.getLogger("crm.billing")

PAYPAL_API = {"live": "https://api-m.paypal.com", "sandbox": "https://api-m.sandbox.paypal.com"}
GRACE_DAYS = 7          # a Payoneer or bank payment: the plan runs this long while our team checks it
OPEN_HOURS = 6          # an unfinished PayPal order is looked at for this long
MANUAL = ("payoneer", "bank")


# ------------------------------------------------------------------ what is owed and how it can be paid

def amount_due(c: Company, plan: str) -> dict:
    p = plans.PLANS[plan]
    first = not (c.billing or {}).get("setup_paid") and bool(p.get("setup"))
    total = p["price"] + (p["setup"] if first else 0)
    words = f"${p['setup']} set-up + ${p['price']} first month" if first else f"${p['price']} for one month"
    return {"plan": plan, "amount": total, "first": first, "words": words}


def methods() -> dict:
    s = settings()
    return {"paypal": bool(s.paypal_client_id and s.paypal_secret), "payoneer": s.payoneer_details, "bank": s.bank_details}


def any_method() -> bool:
    m = methods()
    return bool(m["paypal"] or m["payoneer"] or m["bank"])


def state(c: Company) -> dict:
    b = c.billing or {}
    return {"methods": methods(), "pending": b.get("pending"), "refused": b.get("refused"),
            "dues": {k: amount_due(c, k) for k in plans.PAID}, "history": list(reversed(b.get("paid", [])))[:12]}


# ------------------------------------------------------------------ paying: the one place a plan starts or renews

def apply(db: Session, c: Company, plan: str, ref: str, amount: float, method: str, days: int = clients.MONTH_DAYS) -> bool:
    """A payment arrived. Never counted twice (ref). A demo or an ended plan starts today; a running one is extended."""
    b = dict(c.billing or {})
    if any(x.get("ref") == ref for x in b.get("paid", [])):
        return False
    key = plans.plan_key(c)
    fresh = bool(c.is_demo) or key not in plans.PAID
    was_demo = bool(c.is_demo)
    clients.go_live(db, c, plan, days=days, extend=not fresh, welcome=was_demo)
    b = dict(c.billing or {})
    if amount >= plans.PLANS[plan]["price"] + plans.PLANS[plan].get("setup", 0):
        b["setup_paid"] = True
    b["paid"] = [*b.get("paid", [])[-40:], {"ref": ref, "method": method, "plan": plan, "amount": amount,
                                            "at": datetime.now(timezone.utc).isoformat(), "until": c.paid_until.isoformat()}]
    c.billing = b
    if not was_demo:
        clients.renewed(db, c)
    clients._tell_team(f"Paid: {c.name}, {plans.PLANS[plan]['label']} plan",
                       f"<p>{c.name} paid ${amount:g} by {method}. The plan is on until {c.paid_until:%d %B %Y}.</p>")
    return True


# ------------------------------------------------------------------ PayPal

def _paypal(method: str, path: str, body: dict | None = None) -> dict:
    s = settings()
    base = PAYPAL_API["sandbox" if s.paypal_mode == "sandbox" else "live"]
    auth = base64.b64encode(f"{s.paypal_client_id}:{s.paypal_secret}".encode()).decode()
    tok = httpx.post(f"{base}/v1/oauth2/token", data={"grant_type": "client_credentials"},
                     headers={"Authorization": f"Basic {auth}"}, timeout=20)
    if tok.status_code >= 400:
        raise RuntimeError("PayPal refused the keys. Check the client ID and secret on Connections.")
    r = httpx.request(method, f"{base}{path}", json=body, timeout=30,
                      headers={"Authorization": f"Bearer {tok.json()['access_token']}", "Content-Type": "application/json"})
    data = r.json() if r.content else {}
    if r.status_code >= 400:
        detail = (data.get("details") or [{}])[0].get("issue") or data.get("name") or f"PayPal answered {r.status_code}"
        raise RuntimeError(str(detail))
    return data


def paypal_start(db: Session, c: Company, plan: str) -> str:
    """Make the PayPal order; gives the page the client is sent to."""
    if not methods()["paypal"]:
        raise RuntimeError("PayPal is not set up yet.")
    due = amount_due(c, plan)
    base = settings().public_base_url
    order = _paypal("POST", "/v2/checkout/orders", {
        "intent": "CAPTURE",
        "purchase_units": [{"reference_id": plan, "custom_id": f"{c.id}:{plan}",
                            "description": f"{settings().brand} {plans.PLANS[plan]['label']} plan, {c.name}"[:127],
                            "amount": {"currency_code": plans.CURRENCY, "value": f"{due['amount']:.2f}"}}],
        "application_context": {"brand_name": settings().brand[:120], "user_action": "PAY_NOW", "shipping_preference": "NO_SHIPPING",
                                "return_url": f"{base}/pay/paypal/return", "cancel_url": f"{base}/app#plan"},
    })
    link = next((x["href"] for x in order.get("links", []) if x.get("rel") in ("approve", "payer-action")), "")
    if not link:
        raise RuntimeError("PayPal gave no payment page.")
    b = dict(c.billing or {})
    b["open"] = [*[o for o in b.get("open", []) if _young(o)][-5:], {"id": order["id"], "plan": plan, "at": datetime.now(timezone.utc).isoformat()}]
    c.billing = b
    return link


def _young(o: dict) -> bool:
    try:
        return datetime.fromisoformat(o["at"]) > datetime.now(timezone.utc) - timedelta(hours=OPEN_HOURS)
    except (KeyError, ValueError):
        return False


def paypal_finish(db: Session, order_id: str) -> Company | None:
    """Take the money for an approved order (or read one already taken) and switch the plan on."""
    try:
        order = _paypal("POST", f"/v2/checkout/orders/{order_id}/capture", {})
    except RuntimeError as exc:
        if "ORDER_ALREADY_CAPTURED" not in str(exc) and "ORDER_NOT_APPROVED" not in str(exc):
            raise
        order = _paypal("GET", f"/v2/checkout/orders/{order_id}")
    return settle(db, order)


def settle(db: Session, order: dict) -> Company | None:
    if order.get("status") != "COMPLETED":
        return None
    unit = (order.get("purchase_units") or [{}])[0]
    caps = ((unit.get("payments") or {}).get("captures") or [])
    cap = next((x for x in caps if x.get("status") == "COMPLETED"), None)
    company_id, _, plan = str(unit.get("custom_id") or (cap or {}).get("custom_id") or "").partition(":")
    if not cap or not company_id.isdigit() or plan not in plans.PAID:
        return None
    c = db.get(Company, int(company_id))
    if c is None:
        return None
    amount = float((cap.get("amount") or {}).get("value") or 0)
    if (cap.get("amount") or {}).get("currency_code") != plans.CURRENCY or amount < plans.PLANS[plan]["price"]:
        clients._tell_team(f"Check a payment: {c.name}", f"<p>A PayPal payment of {amount:g} for {c.name} was less than the plan price. The plan was not changed.</p>")
        return None
    apply(db, c, plan, f"paypal:{order.get('id')}", amount, "PayPal")
    b = dict(c.billing or {})
    b["open"] = [o for o in b.get("open", []) if o.get("id") != order.get("id")]
    c.billing = b
    return c


def check_open_orders(db: Session) -> int:
    """Orders whose payer approved but never came back to our page: settled here."""
    if not methods()["paypal"]:
        return 0
    done = 0
    for c in db.scalars(select(Company).where(Company.billing.is_not(None))):
        opened = [o for o in (c.billing or {}).get("open", []) if _young(o)]
        for o in opened:
            try:
                order = _paypal("GET", f"/v2/checkout/orders/{o['id']}")
                if order.get("status") == "APPROVED":
                    done += bool(paypal_finish(db, o["id"]))
                elif order.get("status") == "COMPLETED":
                    done += bool(settle(db, order))
            except Exception:  # noqa: BLE001 - tried again next round
                log.exception("PayPal order %s", o.get("id"))
        if len(opened) != len((c.billing or {}).get("open", [])):
            b = dict(c.billing or {})
            b["open"] = [o for o in b.get("open", []) if _young(o)]
            c.billing = b
    return done


# ------------------------------------------------------------------ Payoneer and bank transfer

def claim(db: Session, c: Company, plan: str, method: str, reference: str) -> dict:
    """The client says it paid by Payoneer or bank. The plan runs at once for a few days; our team confirms."""
    if method not in MANUAL or not methods()[method]:
        raise ValueError("This way of paying is not open.")
    b = dict(c.billing or {})
    if b.get("pending"):
        raise ValueError("Your last payment is still being checked. We confirm it shortly.")
    due = amount_due(c, plan)
    key = plans.plan_key(c)
    fresh = bool(c.is_demo) or key not in plans.PAID
    was_demo = bool(c.is_demo)
    clients.go_live(db, c, plan, days=GRACE_DAYS, extend=not fresh, welcome=was_demo)
    b = dict(c.billing or {})
    b["pending"] = {"method": method, "reference": reference.strip()[:120], "plan": plan, "amount": due["amount"], "first": due["first"],
                    "at": datetime.now(timezone.utc).isoformat(), "fresh": fresh}
    b.pop("refused", None)
    c.billing = b
    name = "Payoneer" if method == "payoneer" else "bank transfer"
    clients._tell_team(f"Check a payment: {c.name} paid by {name}",
                       f"<p>{c.name} says it paid ${due['amount']} ({due['words']}) by {name}.</p><p>Reference: <b>{clients._html(reference)}</b></p>"
                       f"<p>The plan is on for {GRACE_DAYS} days. Open Clients and press <b>Payment received</b> when you see the money "
                       f"(or <b>Not received</b>).</p>")
    return {"until": c.paid_until.isoformat(), "days": GRACE_DAYS}


def decide(db: Session, c: Company, received: bool) -> dict:
    b = dict(c.billing or {})
    p = b.pop("pending", None)
    if not p:
        raise ValueError("No payment is waiting to be checked.")
    c.billing = b
    if received:
        c.paid_until = c.paid_until + timedelta(days=clients.MONTH_DAYS - GRACE_DAYS)
        b = dict(c.billing or {})
        if p.get("first"):
            b["setup_paid"] = True
        b["paid"] = [*b.get("paid", [])[-40:], {"ref": f"{p['method']}:{p['reference']}:{p['at']}", "method": p["method"], "plan": p["plan"],
                                                "amount": p["amount"], "at": datetime.now(timezone.utc).isoformat(), "until": c.paid_until.isoformat()}]
        c.billing = b
        clients.renewed(db, c)
        return {"paid_until": c.paid_until.isoformat()}
    today = schedule.now(c).date()
    c.paid_until = today - timedelta(days=1) if p.get("fresh") else c.paid_until - timedelta(days=GRACE_DAYS)
    b = dict(c.billing or {})
    b["refused"] = {"at": datetime.now(timezone.utc).isoformat(), "reference": p["reference"]}
    c.billing = b
    u = clients._owner(db, c)
    if u:
        clients._mail([u.email], f"We could not find your payment: {c.name}",
                      f"<p>Hi,</p><p>We could not find your payment (reference {clients._html(p['reference'])}). "
                      f"Please reply to this email with a receipt, or pay again on your Plan page.</p>")
    return {"paid_until": c.paid_until.isoformat()}


def remind_team(db: Session) -> int:
    """Once a day while a Payoneer or bank payment waits for the OK."""
    waiting = []
    for c in db.scalars(select(Company).where(Company.billing.is_not(None))):
        p = (c.billing or {}).get("pending")
        if p:
            waiting.append(f"<li>{clients._html(c.name)}: ${p['amount']} by {p['method']}, reference {clients._html(p['reference'])}</li>")
    if not waiting:
        return 0
    clients._tell_team(f"{len(waiting)} payment{'s' if len(waiting) != 1 else ''} to check",
                       f"<p>Open Clients and press Payment received or Not received:</p><ul>{''.join(waiting)}</ul>")
    return len(waiting)
