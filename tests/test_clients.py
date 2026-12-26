"""The parent panel and the client's own setup: choose a package, go live, connect, updates, reminders, appearance."""

import io
import zipfile
from datetime import timedelta

from tests.test_app import admin, env, make_company, owner_client  # noqa: F401


def _company(company_id):
    from app.db import session
    from app.models import Company

    with session() as db:
        c = db.get(Company, company_id)
        db.expunge(c)
        return c


def test_a_demo_chooses_a_package_and_one_step_makes_it_their_own_workspace(admin):
    from sqlalchemy import func, select

    from app.db import session
    from app.models import Call, Contact, Item

    made = make_company(admin, name="Bright Smiles", niche="clinic", email="owner@brightsmiles.example")
    owner = owner_client(made["link"])
    with session() as db:
        seeded = db.scalar(select(func.count()).select_from(Contact).where(Contact.company_id == made["id"]))
        names = [n for (n,) in db.execute(select(Contact.name).where(Contact.company_id == made["id"]).limit(3))]
        items = db.scalar(select(func.count()).select_from(Item).where(Item.company_id == made["id"]))
    assert seeded > 0 and items > 0

    plan = owner.get("/api/plan").json()
    assert plan["is_demo"] and plan["currency"] == "USD" and plan["plans"][1]["setup"] == 499
    assert owner.post("/api/plan/choose", json={"plan": "nonsense"}).status_code == 422
    assert owner.post("/api/plan/choose", json={"plan": "growth"}).status_code == 200
    assert owner.get("/api/plan").json()["chosen"] == "growth"

    # the parent panel: the demo chose Growth; package and use, never their customers
    d = admin.get("/admin/clients").json()
    row = next(c for c in d["clients"] if c["id"] == made["id"])
    assert row["is_demo"] and row["chosen_plan"] == "growth" and d["totals"]["chose"] == 1
    assert {"call_minutes", "call_limit", "ai_replies", "reply_limit", "days_left", "connected"} <= set(row)
    text = admin.get("/admin/clients").text
    assert not any(n and n in text for n in names), "a client's customers never show on the parent panel"
    assert owner.get("/admin/clients").status_code in (401, 403)

    # they paid: Start plan uses the package they chose
    out = admin.post(f"/admin/clients/{made['id']}/start", json={}).json()
    assert out["ok"] and out["plan"] == "growth" and out["cleared"] > 0
    c = _company(made["id"])
    assert not c.is_demo and c.plan == "growth" and c.chosen_plan == "" and c.live_at is not None
    with session() as db:
        assert db.scalar(select(func.count()).select_from(Contact).where(Contact.company_id == made["id"])) == 0
        assert db.scalar(select(func.count()).select_from(Call).where(Call.company_id == made["id"])) == 0
        assert db.scalar(select(func.count()).select_from(Item).where(Item.company_id == made["id"])) == items, "their services and prices stay"
    row = next(x for x in admin.get("/admin/clients").json()["clients"] if x["id"] == made["id"])
    assert row["status"] == "active" and row["plan_label"] == "Growth" and row["days_left"] == 30 and row["monthly"] == 139
    assert owner.get("/auth/me").json()["needs_connect"] is True

    # a renewal adds a month to what is still paid
    renewed = admin.post(f"/admin/clients/{made['id']}/renew", json={}).json()
    assert renewed["paid_until"] == (c.paid_until + timedelta(days=30)).isoformat()


def test_connect_gives_one_code_and_a_form_on_their_website_is_a_lead(admin):
    made = make_company(admin, name="Oak Dental", niche="clinic", demo=False, email="team@oak.example")
    owner = owner_client(made["link"])
    d = owner.get("/api/connect").json()
    key = _company(made["id"]).chat_key
    assert key in d["snippet"] and "widget.js" in d["snippet"] and d["lead_address"].endswith(f"/leads/{key}")
    assert {p["key"] for p in d["platforms"]} >= {"wordpress", "shopify", "wix", "custom"}
    assert not next(s for s in d["sources"] if s["key"] == "website")["connected"]
    assert key in d["developer_note"]

    z = zipfile.ZipFile(io.BytesIO(owner.get("/api/connect/wordpress.zip").content))
    php = z.read(z.namelist()[0]).decode()
    assert "wp_footer" in php and key in php

    # the code on their website sends a contact form
    r = admin.post(f"/leads/{key}", json={"name": "Jane Roe", "email": "jane@roe.example", "message": "Do you do implants?",
                                          "source": "Website form", "page": "https://oak.example/contact"})
    assert r.status_code == 200
    site = next(s for s in owner.get("/api/connect").json()["sources"] if s["key"] == "website")
    assert site["connected"] and site["last_lead"] and site["leads_30d"] == 1
    assert owner.get("/auth/me").json()["needs_connect"] is False

    js = admin.get("/widget.js").text if admin.get("/widget.js").status_code == 200 else admin.get("/static/widget.js").text
    assert 'addEventListener("submit"' in js and "Website form" in js and "password" in js


def test_appearance_is_the_business_own_and_only_safe_values_are_kept(admin):
    made = make_company(admin, name="Rose Spa", niche="salon")
    owner = owner_client(made["link"])
    r = owner.put("/api/appearance", json={
        "brand": "#7C3AED", "sidebar": "light", "icons": "bold", "density": "compact", "corners": "square", "font": "Serif",
        "logo": "javascript:alert(1)", "sidebar_color": "red",
        "menu": {"contacts": {"label": "Clients<script>", "icon": "star"}, "settings": {"hidden": True}, "campaigns": {"hidden": True}, "evil": {"label": "x"}},
        "order": ["inbox", "contacts", "nope"]})
    t = r.json()["theme"]
    assert t["brand"] == "#7c3aed" and t["sidebar"] == "light" and t["icons"] == "bold" and t["font"] == "Serif"
    assert "logo" not in t and "sidebar_color" not in t and "evil" not in t["menu"]
    assert t["menu"]["contacts"] == {"label": "Clientsscript", "icon": "star"}
    assert "hidden" not in t["menu"].get("settings", {}) and t["menu"]["campaigns"]["hidden"] is True
    assert t["order"] == ["inbox", "contacts"]
    assert owner.get("/auth/me").json()["theme"]["brand"] == "#7c3aed"
    assert 'data-color="#7c3aed"' in owner.get("/api/connect").json()["snippet"]
    css = admin.get("/static/ui.css").text
    assert "th-side-light" in css and "th-square" in css


def test_updates_reach_only_the_plans_picked(admin):
    a = make_company(admin, name="Alpha Homes", niche="real_estate", demo=False, email="a@alpha.example")
    b = make_company(admin, name="Beta Homes", niche="real_estate", demo=False, email="b@beta.example")
    admin.post(f"/admin/clients/{a['id']}/start", json={"plan": "starter"})
    admin.post(f"/admin/clients/{b['id']}/start", json={"plan": "growth"})
    out = admin.post("/admin/updates", json={"title": "Auto call is here", "body": "Growth and Pro can now call new leads by itself.",
                                             "plans": ["starter"]}).json()
    assert out["ok"] and out["companies"] == 1
    oa, ob = owner_client(a["link"]), owner_client(b["link"])
    ua = oa.get("/auth/me").json()["updates"]
    assert [u["title"] for u in ua] == ["Auto call is here"] and ob.get("/auth/me").json()["updates"] == []
    assert oa.post(f"/api/updates/{ua[0]['id']}/seen", json={}).status_code == 200
    assert oa.get("/auth/me").json()["updates"] == []
    assert admin.get("/admin/updates").json()["updates"][0]["plans"] == ["starter"]
    assert admin.post("/admin/updates", json={"title": "Bad", "body": "Bad link", "link": "javascript:x"}).status_code == 422


def test_payment_reminders_go_once_on_the_days_before_and_the_dashboard_says_it(admin, monkeypatch):
    from app import clients
    from app.db import session
    from app.models import Company

    made = make_company(admin, name="Gamma Cars", niche="cars", demo=False, email="boss@gamma.example")
    admin.post(f"/admin/clients/{made['id']}/start", json={"plan": "pro"})
    sent = []
    monkeypatch.setattr(clients, "mail_ready", lambda *a, **k: True)
    monkeypatch.setattr(clients, "_mail", lambda to, subject, html: sent.append((to, subject, html)) or True)

    c = _company(made["id"])
    three_before = c.paid_until - timedelta(days=3)
    with session() as db:
        assert clients.send_reminders(db, today=c.paid_until - timedelta(days=10)) == 0
        assert clients.send_reminders(db, today=three_before) == 1
        assert clients.send_reminders(db, today=three_before) == 0, "each reminder goes once"
        assert clients.send_reminders(db, today=c.paid_until + timedelta(days=1)) == 1
    assert sent[0][0] == ["boss@gamma.example"] and "3 days left" in sent[0][2] and "ended" in sent[1][1]

    with session() as db:
        row = db.get(Company, made["id"])
        note = clients.bill_note(row, today=three_before)
        assert note["days_left"] == 3 and not note["late"]
        assert clients.bill_note(row, today=c.paid_until - timedelta(days=20)) is None


def test_a_business_brings_its_own_ai_key_tests_it_and_its_chats_run_on_it(admin, monkeypatch):
    import json

    from app import chat, llm
    from app.db import session
    from app.models import Company, Contact
    from tests.test_app import company_row, open_day

    made = make_company(admin, name="Key Clinic", niche="clinic", demo=False, email="boss@keyclinic.example")
    admin.post(f"/admin/clients/{made['id']}/start", json={"plan": "starter"})
    owner = owner_client(made["link"])
    d = owner.get("/api/ai").json()
    assert not d["on"] and {p["key"] for p in d["providers"]} >= {"anthropic", "openai", "gemini", "groq", "deepseek", "mistral", "openrouter"}
    assert next(p for p in d["providers"] if p["key"] == "openai")["cheap"] == "gpt-4.1-mini"

    sent = []

    def fake_post(base, key, body, timeout=60):  # noqa: ANN001
        sent.append((base, key, body))
        if key == "bad-key":
            raise RuntimeError("401 invalid api key")
        if body["max_tokens"] == 10:
            return {"choices": [{"message": {"content": "OK"}}]}
        if not any(m["role"] == "tool" for m in body["messages"]):
            day = open_day(company_row(made["id"]), 2).isoformat()
            args = {"name": "Lina Haddad", "phone": "0507770001", "day": day, "time": "10:00", "service": "check-up"}
            return {"choices": [{"message": {"content": "", "tool_calls": [{"id": "t1", "type": "function",
                                                                             "function": {"name": "book", "arguments": json.dumps(args)}}]}}]}
        return {"choices": [{"message": {"content": "Done, Lina: booked."}}]}

    monkeypatch.setattr(llm, "_post", fake_post)
    bad = owner.post("/api/ai/test", json={"provider": "openai", "tier": "cheap", "key": "bad-key"}).json()
    assert not bad["ok"] and "refused" in bad["why"]
    r = owner.put("/api/ai", json={"provider": "openai", "tier": "cheap", "key": "bad-key"})
    assert r.status_code == 422, "a key that does not answer is never saved"
    assert owner.post("/api/ai/test", json={"provider": "openai", "tier": "best", "key": "sk-good"}).json()["model"] == "gpt-4.1"
    saved = owner.put("/api/ai", json={"provider": "openai", "tier": "cheap", "key": "sk-good"}).json()
    assert saved["on"] and saved["using"] == "gpt-4.1-mini" and "sk-good" not in owner.get("/api/ai").text
    assert next(c for c in admin.get("/admin/clients").json()["clients"] if c["id"] == made["id"])["own_ai"] == "openai"
    # testing again later needs no key: the saved one is used
    assert owner.post("/api/ai/test", json={"provider": "openai", "tier": "cheap"}).json()["ok"]

    # a chat runs on their key, with the same tools: the booking is made
    with session() as db:
        c = db.get(Company, made["id"])
        conv = chat.conversation(db, c, "web", "visitor-" + "k" * 30)
        chat.add(db, conv, "customer", "Book me a check-up, I'm Lina, 0507770001")
        reply = chat.answer(db, c, conv)
        assert reply.text == "Done, Lina: booked."
        assert conv.contact_id and db.get(Contact, conv.contact_id).name == "Lina Haddad"
    chat_calls = [b for (_, k, b) in sent if b["max_tokens"] == 600]
    assert chat_calls and all(b["model"] == "gpt-4.1-mini" for b in chat_calls) and chat_calls[0]["tools"][0]["type"] == "function"
    assert chat_calls[0]["messages"][0]["role"] == "system" and "Key Clinic" in chat_calls[0]["messages"][0]["content"]

    assert owner.request("DELETE", "/api/ai", json={}).json()["on"] is False


def test_integrations_are_tested_before_they_are_saved_and_email_goes_from_their_own_address(admin, monkeypatch):
    from app import integrations, reports, site_import

    made = make_company(admin, name="Plug Clinic", niche="clinic", demo=False, email="boss@plugclinic.example")
    admin.post(f"/admin/clients/{made['id']}/start", json={"plan": "starter"})
    owner = owner_client(made["link"])
    items = {i["key"]: i for i in owner.get("/api/integrations").json()["items"]}
    assert set(items) == {"ai", "whatsapp", "meta", "mailbox", "email", "payment", "x", "linkedin", "telegram"} and not any(i["on"] for i in items.values())

    # WhatsApp: a wrong token is refused and nothing is saved; a right one connects
    def fake_graph(path, token, fields):  # noqa: ANN001
        if token != "good-token":
            raise ValueError("Invalid OAuth access token.")
        return {"display_phone_number": "+971 50 000 0000", "verified_name": "Plug Clinic", "name": "Plug Clinic", "username": "plugclinic"}

    monkeypatch.setattr(integrations, "_graph", fake_graph)
    bad = owner.post("/api/integrations/whatsapp/test", json={"phone_number_id": "1234567", "token": "nope"}).json()
    assert not bad["ok"] and "refused" in bad["why"]
    assert owner.put("/api/integrations/whatsapp", json={"phone_number_id": "1234567", "token": "nope"}).status_code == 422
    assert not _company(made["id"]).wa_phone_number_id
    ok = owner.put("/api/integrations/whatsapp", json={"phone_number_id": "1234567", "token": "good-token"}).json()
    wa = next(i for i in ok["items"] if i["key"] == "whatsapp")
    assert wa["on"] and wa["last_test"]["ok"] and wa["values"]["has_token"] and "good-token" not in owner.get("/api/integrations").text
    # testing again later uses the saved token
    assert owner.post("/api/integrations/whatsapp/test", json={}).json()["ok"]

    # another business cannot take the same number
    other = make_company(admin, name="Other Clinic", niche="clinic", demo=False, email="boss@otherclinic.example")
    admin.post(f"/admin/clients/{other['id']}/start", json={"plan": "starter"})
    r = owner_client(other["link"]).put("/api/integrations/whatsapp", json={"phone_number_id": "1234567", "token": "good-token"})
    assert r.status_code == 409

    # payment link: must open
    monkeypatch.setattr(site_import, "fetch", lambda url, *a, **k: (_ for _ in ()).throw(RuntimeError("404")) if "broken" in url else "<html></html>")
    assert owner.put("/api/integrations/payment", json={"link": "http://pay.example/x"}).status_code == 422
    assert owner.put("/api/integrations/payment", json={"link": "https://pay.example/broken"}).status_code == 422
    assert owner.put("/api/integrations/payment", json={"link": "https://pay.example/ok"}).status_code == 200
    assert _company(made["id"]).automation["payment_link"] == "https://pay.example/ok"

    # their own email sending: the test logs in (and can send a test to the owner); then mail goes from their address
    sent = []

    class FakeSMTP:
        def __init__(self, host, port):  # noqa: ANN001
            self.host, self.port = host, port

        def __enter__(self):
            return self

        def __exit__(self, *a):  # noqa: ANN002
            return False

        def login(self, user, password):  # noqa: ANN001
            if password != "app-pass":
                raise RuntimeError("535 bad credentials")

        def send_message(self, msg):  # noqa: ANN001
            sent.append((self.host, self.port, msg["From"], msg["To"], msg["Subject"]))

    monkeypatch.setattr(integrations, "_smtp", lambda host, port: FakeSMTP(host, port))
    mail = {"host": "smtp.plugclinic.example", "port": "587", "user": "hello@plugclinic.example", "password": "wrong",
            "from": "hello@plugclinic.example", "name": "Plug Clinic"}
    assert owner.put("/api/integrations/email", json=mail).status_code == 422
    t = owner.post("/api/integrations/email/test", json={**mail, "password": "app-pass", "send_test": True}).json()
    assert t["ok"] and sent and sent[-1][3] == "boss@plugclinic.example" and sent[-1][1] == 587
    assert owner.put("/api/integrations/email", json={**mail, "password": "app-pass"}).status_code == 200
    c = _company(made["id"])
    assert c.smtp["port"] == 587 and "app-pass" not in str(c.smtp) and reports.mail_ready(c)
    assert reports.send_mail(["someone@example.com"], "Hello", "<p>Hi</p>", company=c)
    assert sent[-1][2] == "Plug Clinic <hello@plugclinic.example>" and sent[-1][0] == "smtp.plugclinic.example"

    # remove, and the AI key is not handled here
    assert owner.request("DELETE", "/api/integrations/email", json={}).status_code == 200
    assert not reports.own_mail(_company(made["id"]))
    assert owner.put("/api/integrations/ai", json={}).status_code == 404
