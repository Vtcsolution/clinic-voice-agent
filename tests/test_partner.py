"""The Greatodeal website asks for a demo after a yes on the phone: a trained workspace with a login comes back."""

from tests.test_app import admin, company_row, env  # noqa: F401

KEY = {"X-Partner-Key": "a-long-shared-key-for-tests-1234567890"}
ASK = {"name": "Etobicoke Smiles", "email": "Owner@Smiles.example", "kind": "dental practices", "city": "Etobicoke", "country": "Canada",
       "timezone": "America/Toronto", "contact_name": "Dana", "brief": "They answer after-hours calls the next day. Offer to book the visit.",
       "panels": ["calls", "chat"]}


def test_the_website_gets_a_trained_demo_with_a_login_only_with_the_shared_key(admin, monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    site = TestClient(app, base_url="https://testserver")
    assert site.post("/api/partner/demo", json=ASK, headers=KEY).status_code == 503  # no key set on the CRM: nobody is answered
    monkeypatch.setenv("PARTNER_KEY", KEY["X-Partner-Key"])
    assert site.post("/api/partner/demo", json=ASK).status_code == 401
    assert site.post("/api/partner/demo", json=ASK, headers={"X-Partner-Key": "wrong"}).status_code == 401
    assert site.get("/api/partner/ping", headers=KEY).json()["ok"] is True

    r = site.post("/api/partner/demo", json=ASK, headers=KEY)
    assert r.status_code == 200
    made = r.json()
    assert made["made"] is True and made["niche"] == "clinic" and made["email"] == "owner@smiles.example"
    assert made["link"].startswith("https://crm.test/go/") and made["login"] == "https://crm.test/login" and len(made["password"]) >= 10
    c = company_row(made["id"])
    assert (c.is_demo, c.currency, c.country_code, c.timezone, c.city) == (True, "CAD", "1", "America/Toronto", "Etobicoke")
    assert "after-hours" in c.brief and c.panels == ["calls", "chat"]

    # the business signs in with the email and password it was sent
    owner = TestClient(app, base_url="https://testserver")
    assert owner.post("/auth/login", json={"email": "owner@smiles.example", "password": made["password"]}).status_code == 200
    me = owner.get("/auth/me").json()
    assert me["company"]["name"] == "Etobicoke Smiles" and "pipeline" in me["company"]["hidden_pages"]

    # asked again (the email is sent again): the same workspace, a new password, the old one stops working
    again = site.post("/api/partner/demo", json={**ASK, "brief": ""}, headers=KEY).json()
    assert again["id"] == made["id"] and again["made"] is False and again["password"] != made["password"]
    assert "after-hours" in company_row(made["id"]).brief
    fresh = TestClient(app, base_url="https://testserver")
    assert fresh.post("/auth/login", json={"email": "owner@smiles.example", "password": made["password"]}).status_code == 401
    assert fresh.post("/auth/login", json={"email": "owner@smiles.example", "password": again["password"]}).status_code == 200

    # an email that already has a real account is never taken over
    real = admin.post("/admin/companies", json={"name": "Real Co", "niche": "salon", "demo": False, "owner_email": "boss@real.example"}).json()
    assert real["ok"] is True
    assert site.post("/api/partner/demo", json={**ASK, "email": "boss@real.example"}, headers=KEY).status_code == 409


def test_the_kind_of_business_picks_the_niche():
    from app.routes.partner import niche_for

    assert [niche_for(k) for k in ("Dental practices", "law firms", "Salons and spas", "real estate agencies", "plumbers", "")] == \
        ["clinic", "services", "salon", "real_estate", "home", "services"]
    assert niche_for("anything", "boats") == "boats"


def test_the_website_on_the_same_server_needs_no_key_and_runs_the_engine_from_its_own_admin(admin, monkeypatch):
    from fastapi.testclient import TestClient

    from app import voice
    from app.main import app

    monkeypatch.setenv("RETELL_API_KEY", "")
    monkeypatch.setenv("RETELL_PUBLIC_KEY", "")
    outside = TestClient(app, base_url="https://testserver")
    local = TestClient(app, base_url="http://127.0.0.1:8300", client=("127.0.0.1", 50000))
    assert outside.get("/api/partner/ping").status_code == 503
    # a call that passed the web server carries the visitor's address: never local, whatever it claims
    assert local.get("/api/partner/ping", headers={"X-Forwarded-For": "203.0.113.9"}).status_code == 503
    assert local.get("/api/partner/ping", headers={"X-Real-IP": "203.0.113.9"}).status_code == 503

    status = local.get("/api/partner/ping").json()
    assert status["ok"] is True and status["chat"] is False and status["voice"] is False and status["demos"] == 0

    # the keys are typed on the website's admin; only the chat and voice ones can be set this way
    r = local.put("/api/partner/connections/voice", json={"values": {"RETELL_API_KEY": "key_from_site", "RETELL_PUBLIC_KEY": "public_from_site"}})
    assert r.status_code == 200 and r.json()["voice_key"] is True and r.json()["voice_public_key"] is True and r.json()["voice"] is False
    assert local.put("/api/partner/connections/chat", json={"values": {"ANTHROPIC_API_KEY": "sk-test"}}).json()["chat"] is True
    assert local.put("/api/partner/connections/email", json={"values": {"SMTP_HOST": "x"}}).status_code == 404
    monkeypatch.setattr(voice, "setup_agents", lambda: (_ for _ in ()).throw(RuntimeError("The voice platform said no.")))
    assert local.post("/api/partner/voice/setup").status_code == 409

    made = local.post("/api/partner/demo", json={**ASK, "website": ""}).json()
    assert made["made"] is True
    assert local.get("/api/partner/ping").json()["demos"] == 1
    assert "after-hours" in local.get(f"/api/partner/demos/{made['id']}").json()["brief"]
    r = local.put(f"/api/partner/demos/{made['id']}/train", json={"brief": "Closed on Sundays. Always offer the Tuesday clinic.", "agent_name": "Maya"})
    assert r.status_code == 200
    c = company_row(made["id"])
    assert c.brief.startswith("Closed on Sundays") and c.agent_name == "Maya"
    link = local.post(f"/api/partner/demos/{made['id']}/open").json()["link"]
    viewer = TestClient(app, base_url="https://testserver")
    assert viewer.get(link.replace("https://crm.test", ""), follow_redirects=False).status_code == 303
    assert viewer.get("/auth/me").json()["company"]["name"] == "Etobicoke Smiles"
    # a real company is never reachable this way
    real = admin.post("/admin/companies", json={"name": "Real Co", "niche": "salon", "demo": False, "owner_email": "boss@real.example"}).json()
    assert local.put(f"/api/partner/demos/{real['id']}/train", json={"brief": "x"}).status_code == 404
    assert local.post(f"/api/partner/demos/{real['id']}/open").status_code == 404


def test_a_demo_outside_the_uae_speaks_of_its_own_place_money_and_clock_and_never_of_sample_services(admin):
    from fastapi.testclient import TestClient

    from app import prompts
    from app.db import session
    from app.main import app
    from app.models import Company, Item
    from app.niches import NICHES
    from sqlalchemy import select

    local = TestClient(app, base_url="http://127.0.0.1:8300", client=("127.0.0.1", 50000))
    made = local.post("/api/partner/demo", json={**ASK, "website": ""}).json()
    with session() as db:
        c = db.get(Company, made["id"])
        # its website was not read: no made-up services, prices or staff are left for the assistant to say
        assert db.scalars(select(Item).where(Item.company_id == c.id)).all() == [] and c.resources == [] and c.knowledge == ""
        chat = prompts.chat_prompt(c, "web", "Monday")
        assert "UAE" not in chat and "AED" not in chat and "dirham" not in chat
        assert "City: Etobicoke" in chat and "Prices are in CAD" in chat
        said = prompts.voice_variables(c)
        assert said["business_time"] and "Etobicoke" in said["business_facts"]
    for n in NICHES.values():
        voice = prompts.voice_prompt(n)
        assert "UAE" not in voice and "dirham" not in voice and "{{business_time}}" in voice and "{{current_time}}" not in voice
