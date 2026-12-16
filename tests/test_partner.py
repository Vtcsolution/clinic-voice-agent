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
