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


def test_the_website_learns_what_a_business_does_in_its_demo_and_a_demo_shows_no_prices(admin):
    from fastapi.testclient import TestClient

    from app import voice
    from app.db import session
    from app.main import app

    chrome = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}
    local = TestClient(app, base_url="http://127.0.0.1:8300", client=("127.0.0.1", 50000))
    made = local.post("/api/partner/demo", json={**ASK, "website": ""}).json()
    slug = made["page"].rsplit("/", 1)[1]
    assert local.get("/api/partner/activity").json() == {"ok": True, "events": [], "last": 0}

    # our own team looks at it from the website's admin: nothing is counted, in the dashboard or on the page
    team = TestClient(app, base_url="https://testserver", headers=chrome)
    look = local.post(f"/api/partner/demos/{made['id']}/open").json()["link"]
    assert team.get(look.replace("https://crm.test", ""), follow_redirects=False).headers["location"] == "/app"
    team.post("/api/seen", json={"page": "inbox"})
    cfg = team.get(f"/api/public/business/{slug}").json()
    assert cfg["voice"]["metadata"]["look"] == "1"
    team.post(f"/chat/{cfg['chat_key']}/send", json={"visitor": "t" * 32, "text": "just testing"})
    fresh = TestClient(app, base_url="https://testserver", headers=chrome)
    assert fresh.get(f"/api/public/business/{slug}?team=1").json()["voice"]["metadata"]["look"] == "1"
    fresh.get(f"/api/public/business/{slug}")                                  # the mark stays on that browser
    with session() as db:
        voice.record(db, company_row(made["id"]), "call_ended", {"call_id": "w0", "call_type": "web_call", "start_timestamp": 0, "end_timestamp": 9000, "metadata": {"look": "1"}})
    assert local.get("/api/partner/activity").json()["events"] == []

    # the business itself
    them = TestClient(app, base_url="https://testserver", headers=chrome)
    assert them.get(made["link"].replace("https://crm.test", ""), follow_redirects=False).status_code == 303
    them.post("/api/seen", json={"page": "inbox"})
    them.post("/api/seen", json={"page": "inbox"})                             # again within half an hour: said once
    them.post("/api/seen", json={"page": "nonsense"})
    them.post("/api/seen", json={"plan": "growth", "by": "whatsapp"})
    page = them.get(f"/api/public/business/{slug}").json()
    assert "look" not in page["voice"]["metadata"]
    them.post(f"/chat/{page['chat_key']}/send", json={"visitor": "v" * 32, "text": "Does AXA cover laser?"})
    with session() as db:
        voice.record(db, company_row(made["id"]), "call_ended", {"call_id": "w1", "call_type": "web_call", "start_timestamp": 0, "end_timestamp": 42000})
    again = TestClient(app, base_url="https://testserver", headers=chrome)
    assert again.post("/auth/login", json={"email": made["email"], "password": made["password"]}).status_code == 200

    out = local.get("/api/partner/activity").json()
    assert [(e["kind"], e["text"]) for e in out["events"]] == [
        ("signin", "Opened the demo with the one-click link"), ("page", "Opened the page: Inbox"), ("plan", "Asked for the Growth plan on WhatsApp"),
        ("agents", "Opened their AI agents page"), ("chat", 'Wrote to the AI in the chat: "Does AXA cover laser?"'),
        ("call", "Talked to the AI voice agent for 42 seconds"), ("signin", "Signed in with the email and password")]
    assert all(e["demo"] == made["id"] and e["at"] for e in out["events"]) and out["last"] == out["events"][-1]["id"]
    assert local.get(f"/api/partner/activity?after={out['last']}").json()["events"] == []
    assert TestClient(app, base_url="https://testserver").get("/api/partner/activity").status_code == 503

    # a demo's Plan page: the plans with their prices to choose from; the pay link comes after "Choose this plan"
    plan = them.get("/api/plan").json()
    assert [(x["setup"], x["price"]) for x in plan["plans"]] == [(299, 79), (499, 139), (799, 199)] and all(x["pay_link"] == "" for x in plan["plans"])
    js = admin.get("/static/app.js").text
    assert plan["whatsapp"] == "923011060841" and len(plan["plans"][2]["features"]) > len(plan["plans"][0]["features"])
    assert any("find new companies" in f for f in plan["plans"][2]["features"]) and any("Auto call" in f for f in plan["plans"][1]["features"])
    assert "Ask on WhatsApp" in js and "Ask by email" in js and "see-plans" in js and "Ask for a plan to make it your real workspace" in js
    assert "see-pulse" in admin.get("/static/ui.css").text



SITE = {
    "https://smiles.example": '<html><body><nav><a href="/">Home</a> <a href="/services">Services</a> <a href="/contact">Contact</a></nav>'
                              '<h1>Etobicoke Smiles</h1><p>Family dentist in Etobicoke since 1998, caring for children and adults alike.</p>'
                              '<a href="/about/">About us</a> <a href="https://other.example/x">Partner</a> <a href="/logo.png">Logo</a>'
                              '<a href="mailto:hi@smiles.example">Mail</a> <a href="/wp-admin/">Admin</a><footer>Call us 416 555 0100</footer></body></html>',
    "https://smiles.example/services": '<html><body><nav><a href="/">Home</a> <a href="/services">Services</a> <a href="/contact">Contact</a></nav>'
                                       '<h2>Whitening</h2><p>Teeth whitening in one hour, from 350 dollars.</p><footer>Call us 416 555 0100</footer></body></html>',
    "https://smiles.example/contact": '<html><body><nav><a href="/">Home</a> <a href="/services">Services</a> <a href="/contact">Contact</a></nav>'
                                      '<p>Open Monday to Friday 9 to 5. Free parking behind the clinic.</p><footer>Call us 416 555 0100</footer></body></html>',
    "https://smiles.example/about": '<html><body><nav><a href="/">Home</a> <a href="/services">Services</a> <a href="/contact">Contact</a></nav>'
                                    '<p>Dr Dana Lee leads the team.</p><a href="/emergency">Emergency</a><footer>Call us 416 555 0100</footer></body></html>',
    "https://smiles.example/emergency": '<html><body><p>Same-day emergency visits for toothache and broken teeth.</p></body></html>',
}


def _fake_site(monkeypatch, pages):
    from app import site_import

    asked = []

    def fetch(url):
        asked.append(url)
        url = url.rstrip("/")
        if url not in pages:
            raise ValueError("The website answered 404.")
        return pages[url]

    monkeypatch.setattr(site_import, "fetch", fetch)
    return asked


def test_every_page_of_a_website_is_read_once_its_menu_and_footer_kept_once(monkeypatch):
    from app import site_import

    asked = _fake_site(monkeypatch, SITE)
    text, pages = site_import.read_site("smiles.example")
    assert sorted(u.rstrip("/") for u in pages) == sorted(SITE)                      # links followed, two levels deep
    assert not any("other.example" in u or "logo.png" in u or "wp-admin" in u or "mailto" in u for u in asked)
    for words in ("since 1998", "Whitening", "Free parking", "Dr Dana Lee", "Same-day emergency"):
        assert words in text
    assert text.count("Call us 416 555 0100") == 1 and "=== PAGE /services ===" in text


def test_a_sitemap_brings_pages_no_link_points_to(monkeypatch):
    from app import site_import

    pages = {**SITE, "https://smiles.example/sitemap.xml": "<urlset><url><loc>https://smiles.example/hidden-offer</loc></url></urlset>",
             "https://smiles.example/hidden-offer": "<html><body><p>New patients get a free check-up in January.</p></body></html>"}
    _fake_site(monkeypatch, pages)
    text, read = site_import.read_site("https://smiles.example")
    assert "https://smiles.example/hidden-offer" in read and "free check-up in January" in text


def test_the_website_asks_for_a_demo_only_after_the_whole_site_is_read_and_learned(admin, monkeypatch):
    from fastapi.testclient import TestClient
    from sqlalchemy import func, select

    from app import site_import
    from app.db import session
    from app.main import app
    from app.models import Company

    local = TestClient(app, base_url="http://127.0.0.1:8300", client=("127.0.0.1", 50000))
    strict = {**ASK, "require_site": True}
    count = lambda: in_db(lambda db: db.scalar(select(func.count()).select_from(Company).where(Company.is_demo.is_(True))))  # noqa: E731

    # no website: nothing is made
    r = local.post("/api/partner/demo", json={**strict, "website": ""})
    assert r.status_code == 422 and "No website" in r.json()["detail"]
    # the website cannot be opened: nothing is made, nothing is kept
    _fake_site(monkeypatch, {})
    r = local.post("/api/partner/demo", json={**strict, "website": "smiles.example"})
    assert r.status_code == 422 and "Website not read" in r.json()["detail"] and count() == 0

    # it opens: every page is read, the assistants learn it, then the login comes back
    _fake_site(monkeypatch, SITE)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    seen = {}

    def extract(company, text, client=None):
        seen["text"] = text
        return {"knowledge": "Whitening in one hour.\nFree parking behind the clinic.", "hours": {"0": [["09:00", "17:00"]]},
                "items": [{"title": "Teeth whitening", "price": 350, "price_note": "from"}]}

    monkeypatch.setattr(site_import, "extract", extract)
    made = local.post("/api/partner/demo", json={**strict, "website": "smiles.example"}).json()
    assert "site" in made, made
    assert made["site"]["pages"] == 5 and made["site"]["knowledge"] is True and made["site"]["items"] == 1 and made["password"]
    assert "Same-day emergency" in seen["text"]
    with session() as db:
        c = db.get(Company, made["id"])
        assert "Free parking" in c.knowledge
        from app import prompts
        assert "Free parking" in prompts.voice_variables(c)["business_facts"] and "Free parking" in prompts.chat_prompt(c, "web", "Monday")

    # a site that says nothing about the business is not "read"
    monkeypatch.setattr(site_import, "extract", lambda company, text, client=None: {})
    r = local.post("/api/partner/demo", json={**strict, "email": "two@smiles.example", "website": "smiles.example"})
    assert r.status_code == 422 and "nothing about the business" in r.json()["detail"]


def in_db(fn):
    from app.db import session

    with session() as db:
        return fn(db)


def test_the_website_starts_a_pilot_then_a_paid_plan_and_reads_the_real_numbers(admin, monkeypatch):
    from datetime import date, datetime, timedelta, timezone

    from fastapi.testclient import TestClient

    from app.main import app
    from app.models import Call, Company, Contact

    monkeypatch.setenv("PARTNER_KEY", KEY["X-Partner-Key"])
    monkeypatch.setenv("PAY_LINK_GROWTH", "https://pay.example/growth")
    site = TestClient(app, base_url="https://testserver")
    assert site.get("/api/partner/plans").status_code == 401
    # the website saves the pay links of the plans from its own admin
    assert site.put("/api/partner/connections/pay", json={"values": {"PAY_LINK_PRO": "https://pay.example/pro"}}, headers=KEY).status_code == 200
    p = site.get("/api/partner/plans", headers=KEY).json()
    assert [x["key"] for x in p["plans"]] == ["starter", "growth", "pro"] and p["currency"] == "USD"
    assert p["plans"][1]["pay_link"] == "https://pay.example/growth" and p["plans"][0]["price"] == 79 and p["plans"][0]["setup"] == 299
    assert p["plans"][2]["pay_link"] == "https://pay.example/pro"

    made = site.post("/api/partner/demo", json=ASK, headers=KEY).json()
    cid = made["id"]
    before = datetime.now(timezone.utc).isoformat()
    # the pilot: real for 7 days, with the chat code and a sign-in link
    r = site.post(f"/api/partner/companies/{cid}/plan", json={"plan": "starter", "days": 7}, headers=KEY)
    assert r.status_code == 200
    j = r.json()
    assert j["plan"] == "starter" and j["widget"].startswith('<script src="https://crm.test/widget.js"') and j["link"].startswith("https://crm.test/go/")
    c = company_row(cid)
    assert c.is_demo is False and c.plan == "starter"
    until = c.paid_until
    assert (until - date.today()).days in (6, 7, 8)
    # paid: a month added to what is left, as a renewal
    j = site.post(f"/api/partner/companies/{cid}/plan", json={"plan": "growth", "days": 30, "extend": True}, headers=KEY).json()
    assert j["plan"] == "growth" and date.fromisoformat(j["paid_until"]) == until + timedelta(days=30)
    assert site.post(f"/api/partner/companies/{cid}/plan", json={"plan": "gold", "days": 30}, headers=KEY).status_code == 422
    # a workspace the website did not make is not touched
    other = in_db(lambda db: db.query(Company).filter(Company.prospect_email == "", Company.is_demo.is_(False)).first())
    if other is not None:
        assert site.post(f"/api/partner/companies/{other.id}/plan", json={"plan": "starter", "days": 7}, headers=KEY).status_code == 404

    # numbers since the pilot began: the demo's sample people are older and not counted
    def add(db):
        db.add(Contact(company_id=cid, name="New Lead", phone="+15550001111"))
        db.add(Call(company_id=cid, call_id="pilot-call-1", duration_sec=125))
    in_db(add)
    u = site.get(f"/api/partner/companies/{cid}/usage", params={"since": before}, headers=KEY).json()
    assert (u["calls"], u["call_minutes"], u["leads"], u["plan"]) == (1, 3, 1, "growth")
    assert site.get(f"/api/partner/companies/{cid}/usage", params={"since": "soon"}, headers=KEY).status_code == 422
