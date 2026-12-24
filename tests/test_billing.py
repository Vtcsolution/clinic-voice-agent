"""Clients pay by themselves: PayPal starts and renews the plan with no button; Payoneer and bank need one OK.
New clients who connected nothing are nudged; call agents update themselves after an update."""

from datetime import datetime, timedelta, timezone

from tests.test_app import admin, env, make_company, owner_client  # noqa: F401
from tests.test_clients import _company


def test_a_demo_pays_with_paypal_and_its_plan_starts_by_itself_then_renews(admin, monkeypatch):
    from app import billing
    from app.db import session

    monkeypatch.setenv("PAYPAL_CLIENT_ID", "client-id")
    monkeypatch.setenv("PAYPAL_SECRET", "secret")
    orders: dict[str, dict] = {}
    calls = []

    def fake_paypal(method, path, body=None):  # noqa: ANN001
        calls.append((method, path))
        if method == "POST" and path == "/v2/checkout/orders":
            oid = f"ORD{len(orders) + 1}"
            unit = body["purchase_units"][0]
            orders[oid] = {"id": oid, "status": "CREATED", "unit": unit}
            return {"id": oid, "links": [{"rel": "approve", "href": f"https://paypal.example/approve/{oid}"}]}
        oid = path.split("/")[4]
        o = orders[oid]
        if path.endswith("/capture"):
            if o["status"] == "COMPLETED":
                raise RuntimeError("ORDER_ALREADY_CAPTURED")
            if o["status"] != "APPROVED":
                raise RuntimeError("ORDER_NOT_APPROVED")
            o["status"] = "COMPLETED"
        unit = o["unit"]
        caps = [{"status": "COMPLETED", "amount": unit["amount"], "custom_id": unit["custom_id"]}] if o["status"] == "COMPLETED" else []
        return {"id": oid, "status": o["status"], "purchase_units": [{"custom_id": unit["custom_id"], "payments": {"captures": caps}}]}

    monkeypatch.setattr(billing, "_paypal", fake_paypal)
    made = make_company(admin, name="Pay Clinic", niche="clinic", email="owner@payclinic.example")
    owner = owner_client(made["link"])
    pay = owner.get("/api/pay").json()
    assert pay["methods"]["paypal"] and pay["dues"]["starter"]["amount"] == 79 + 299 and pay["dues"]["starter"]["first"]

    url = owner.post("/api/pay/paypal", json={"plan": "starter"}).json()["url"]
    assert url == "https://paypal.example/approve/ORD1"
    assert orders["ORD1"]["unit"]["amount"]["value"] == "378.00"
    # they came back without paying: nothing changes
    back = owner.get("/pay/paypal/return?token=ORD1", follow_redirects=False)
    assert back.status_code == 303 and back.headers["location"].endswith("#plan/check")
    assert _company(made["id"]).is_demo
    # they paid on PayPal and came back: the demo is now their workspace
    orders["ORD1"]["status"] = "APPROVED"
    back = owner.get("/pay/paypal/return?token=ORD1", follow_redirects=False)
    assert back.headers["location"].endswith("#plan/paid")
    c = _company(made["id"])
    assert not c.is_demo and c.plan == "starter" and c.live_at is not None and c.billing["setup_paid"]
    first_until = c.paid_until
    # coming back twice never counts twice
    owner.get("/pay/paypal/return?token=ORD1", follow_redirects=False)
    assert _company(made["id"]).paid_until == first_until

    # next month: only the monthly price; they pay but close the page; the order is settled by itself
    assert owner.get("/api/pay").json()["dues"]["starter"]["amount"] == 79
    owner.post("/api/pay/paypal", json={"plan": "starter"})
    assert orders["ORD2"]["unit"]["amount"]["value"] == "79.00"
    orders["ORD2"]["status"] = "APPROVED"
    with session() as db:
        assert billing.check_open_orders(db) == 1
    c = _company(made["id"])
    assert c.paid_until == first_until + timedelta(days=30) and len(c.billing["paid"]) == 2 and not c.billing["open"]
    row = next(x for x in admin.get("/admin/clients").json()["clients"] if x["id"] == made["id"])
    assert row["last_paid"]["method"] == "PayPal" and row["last_paid"]["amount"] == 79


def test_payoneer_or_bank_starts_the_plan_at_once_and_one_ok_completes_the_month(admin, monkeypatch):
    monkeypatch.setenv("PAYONEER_DETAILS", "pay@greatodeal.example")
    monkeypatch.setenv("BANK_DETAILS", "Greatodeal, Bank X, IBAN AE00 0000")
    made = make_company(admin, name="Bank Cars", niche="cars", email="boss@bankcars.example")
    owner = owner_client(made["link"])
    assert owner.post("/api/pay/manual", json={"plan": "growth", "method": "payoneer", "reference": ""}).status_code == 422
    assert owner.post("/api/pay/manual", json={"plan": "growth", "method": "cash", "reference": "abc"}).status_code == 409
    r = owner.post("/api/pay/manual", json={"plan": "growth", "method": "payoneer", "reference": "PY-12345"}).json()
    assert r["days"] == 7
    c = _company(made["id"])
    assert not c.is_demo and c.plan == "growth" and c.billing["pending"]["amount"] == 139 + 499
    grace_until = c.paid_until
    assert owner.post("/api/pay/manual", json={"plan": "growth", "method": "bank", "reference": "again"}).status_code == 409
    d = admin.get("/admin/clients").json()
    assert d["totals"]["to_check"] == 1
    assert owner.post(f"/admin/clients/{made['id']}/payment", json={"received": True}).status_code in (401, 403)
    assert admin.post(f"/admin/clients/{made['id']}/payment", json={"received": True}).json()["ok"]
    c = _company(made["id"])
    assert c.paid_until == grace_until + timedelta(days=23) and "pending" not in c.billing and c.billing["setup_paid"]

    # a renewal by bank that never arrived: the extra days are taken back
    owner.post("/api/pay/manual", json={"plan": "growth", "method": "bank", "reference": "TT-9"})
    assert _company(made["id"]).paid_until == grace_until + timedelta(days=30)
    admin.post(f"/admin/clients/{made['id']}/payment", json={"received": False})
    c = _company(made["id"])
    assert c.paid_until == grace_until + timedelta(days=23) and c.billing["refused"]["reference"] == "TT-9"
    assert admin.post(f"/admin/clients/{made['id']}/payment", json={"received": True}).status_code == 409


def test_a_new_client_who_connected_nothing_is_nudged_on_days_2_5_and_10(admin, monkeypatch):
    from app import clients
    from app.db import session
    from app.models import Company

    made = make_company(admin, name="Quiet Salon", niche="salon", demo=False, email="boss@quiet.example")
    admin.post(f"/admin/clients/{made['id']}/start", json={"plan": "starter"})
    sent = []
    monkeypatch.setattr(clients, "mail_ready", lambda *a, **k: True)
    monkeypatch.setattr(clients, "_mail", lambda to, subject, html: sent.append((to, subject, html)) or True)
    live = _company(made["id"]).live_at.replace(tzinfo=timezone.utc) if _company(made["id"]).live_at.tzinfo is None else _company(made["id"]).live_at
    with session() as db:
        assert clients.nudge_connect(db, now=live + timedelta(days=1)) == 0
        assert clients.nudge_connect(db, now=live + timedelta(days=2, hours=1)) == 1
        assert clients.nudge_connect(db, now=live + timedelta(days=3)) == 0, "once per step"
    assert sent[0][0] == ["boss@quiet.example"] and "widget.js" in sent[0][2] and "/go/" in sent[0][2]
    with session() as db:   # their website starts sending: no more nudges
        db.get(Company, made["id"]).site_seen_at = datetime.now(timezone.utc)
    with session() as db:
        assert clients.nudge_connect(db, now=live + timedelta(days=6)) == 0
    assert len(sent) == 1


def test_call_agents_update_themselves_when_what_they_are_told_changes(monkeypatch):
    from app import voice
    from app.db import session

    assert voice.signature() == voice.signature()
    assert voice.auto_setup() == "off", "no voice key: nothing to do"
    monkeypatch.setenv("RETELL_API_KEY", "key")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://crm.example")
    runs = []
    monkeypatch.setattr(voice, "setup_agents", lambda: runs.append(1) or ["ok"])
    assert voice.auto_setup() == "updated"
    with session() as db:
        for n in voice.NICHES.values():
            voice.store(db, voice.agent_key(n.key), f"agent_{n.key}")
    assert voice.auto_setup() == "same" and len(runs) == 1
    monkeypatch.setattr(voice, "signature", lambda: "changed-by-an-update")
    assert voice.auto_setup() == "updated" and len(runs) == 2
