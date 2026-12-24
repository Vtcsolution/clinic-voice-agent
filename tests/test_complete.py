"""Every industry, requests the owner confirms with one button, the bell, email opens with best-time sending, receipts."""

from datetime import datetime, timezone

from tests.test_app import admin, company_row, env, make_company, open_day, owner_client, tool  # noqa: F401


def test_every_industry_makes_a_working_demo(admin):
    from app.niches import NICHES

    assert {"boats", "hotel", "restaurant", "home", "fitness", "education", "travel"} <= set(NICHES)
    for key, n in NICHES.items():
        out = make_company(admin, f"Demo {key}", key)
        owner = owner_client(out["link"])
        assert owner.get("/api/overview").status_code == 200, key
        assert len(owner.get("/api/items").json()["items"]) == len(n.sample_items), key
        assert owner.get("/api/automation").json()["automation"]["confirm_first"] is n.confirm_first, key
        assert any(s["key"] == "booked" or s["key"] in ("viewing", "test_drive") for s in n.stages) or key in ("trademark", "services"), key


def test_a_boat_trip_is_a_request_until_the_owner_confirms_and_the_ai_tells_the_customer(admin):
    from app import prompts

    out = make_company(admin, "Blue Wave Yachts", "boats")
    cid = out["id"]
    company = company_row(cid)
    assert "check availability with our team and confirm shortly" in prompts.chat_prompt(company, "web", "Monday")
    day = open_day(company, 3).isoformat()
    first = tool(admin, cid, "check_availability", day=day)["open_times"][0]
    made = tool(admin, cid, "book", name="Omar Haddad", phone="050 555 0199", day=day, time=first, service="55ft Yacht")
    assert made["ok"] and made["waiting"] and "NOT confirmed" in made["say"] and "Booked" not in made["say"]

    owner = owner_client(out["link"])
    o = owner.get("/api/overview").json()
    assert [b["name"] for b in o["waiting"]] == ["Omar Haddad"] and o["waiting"][0]["approval"] == "waiting"
    person = owner.get("/api/contacts?q=Omar").json()["contacts"][0]
    assert person["stage"] == "waiting"

    # the bell hears it: the request came from the AI, not from the team
    bell = owner.get("/api/notices").json()
    assert bell["last"] > 0 and any("waiting for your OK" in x["text"] for x in bell["items"])
    assert owner.get(f"/api/notices?after={bell['last']}").json()["new"] == 0

    bid = o["waiting"][0]["id"]
    r = owner.post(f"/api/bookings/{bid}/approve/yes", json={})
    assert r.status_code == 200 and r.json()["told"] == "task"      # no WhatsApp, no chat: the team gets a job with the words
    assert owner.get("/api/overview").json()["waiting"] == []
    assert owner.get("/api/contacts?q=Omar").json()["contacts"][0]["stage"] == "booked"
    jobs = owner.get("/api/tasks").json()
    assert any("is confirmed" in t["title"] for group in jobs.values() if isinstance(group, list) for t in group)
    assert owner.post(f"/api/bookings/{bid}/approve/yes", json={}).status_code == 409
    assert owner.get("/api/notices").json()["last"] >= bell["last"]

    # not available: the slot is free again
    second = tool(admin, cid, "book", name="Lena Brandt", phone="0505550188", day=day, time=first, service="Speed boat")
    assert not second["ok"]                                          # the confirmed trip holds the time
    other = tool(admin, cid, "check_availability", day=day)["open_times"][0]
    asked = tool(admin, cid, "book", name="Lena Brandt", phone="0505550188", day=day, time=other, service="Speed boat")
    assert asked["waiting"]
    assert owner.post(f"/api/bookings/{asked['booking_id']}/approve/no", json={}).json()["told"] == "task"
    assert other in tool(admin, cid, "check_availability", day=day)["open_times"]
    assert owner.post(f"/api/bookings/{asked['booking_id']}/approve/maybe", json={}).status_code == 404

    # a booking the team types in itself is booked at once
    mine = owner.post("/api/bookings", json={"name": "Walk In", "phone": "0505550177", "day": day, "time": other, "what": "Speed boat"}).json()
    assert mine["ok"] and "waiting" not in mine


def test_the_owner_can_turn_confirm_first_on_for_any_business_and_the_answer_goes_into_the_chat(admin):
    from app import automation, chat
    from app.db import session
    from app.models import Appointment, Company, Contact

    out = make_company(admin, "Glow Salon", "salon")
    cid = out["id"]
    owner = owner_client(out["link"])
    a = owner.get("/api/automation").json()["automation"]
    assert a["confirm_first"] is False
    a.update(confirm_first=True, payment_link="https://pay.test/glow", confirm_text="Yes {name}: {what}, {day} at {time}.")
    assert owner.put("/api/automation", json=a).status_code == 200
    company = company_row(cid)
    day = open_day(company, 2).isoformat()
    first = tool(admin, cid, "check_availability", day=day, service="Gel manicure")["open_times"][0]
    made = tool(admin, cid, "book", name="Rita Moreno", phone="0505550166", day=day, time=first, service="Gel manicure")
    assert made["waiting"]
    with session() as db:   # she wrote on the website chat
        c = db.get(Company, cid)
        person = db.get(Contact, db.get(Appointment, made["booking_id"]).contact_id)
        conv = chat.conversation(db, c, "web", "visitor-1", "Rita")
        conv.contact_id = person.id
        conv_id = conv.id
    r = owner.post(f"/api/bookings/{made['booking_id']}/approve/yes", json={}).json()
    assert r["told"] == "chat"
    said = owner.get(f"/api/inbox/{conv_id}").json()["messages"][-1]["text"]
    assert said.startswith("Yes Rita: Gel manicure") and "https://pay.test/glow" in said
    with session() as db:
        row = db.get(Appointment, made["booking_id"])
        assert (row.approval, row.deposit_status, row.status) == ("confirmed", "requested", "booked")
    assert automation.DEFAULTS["decline_text"]


def test_a_receipt_opens_only_with_its_own_link(admin):
    out = make_company(admin, "Delta Dental", "clinic")
    cid = out["id"]
    owner = owner_client(out["link"])
    day = open_day(company_row(cid), 2).isoformat()
    first = tool(admin, cid, "check_availability", day=day)["open_times"][0]
    made = tool(admin, cid, "book", name="Dana <b>Reyes</b>", phone="0505550142", day=day, time=first, service="cleaning")
    assert made["ok"] and "waiting" not in made
    row = next(b for d in owner.get(f"/api/calendar?start={day}").json()["days"] for b in d["bookings"] if b["id"] == made["booking_id"])
    page = admin.get(row["receipt"])
    assert page.status_code == 200 and "Booking summary" in page.text and "Dana &lt;b&gt;Reyes" in page.text and "<b>Reyes" not in page.text
    owner.post(f"/api/bookings/{made['booking_id']}/deposit/paid", json={})
    paid = admin.get(row["receipt"]).text
    assert "<title>Receipt" in paid and "Paid" in paid and "Delta Dental" in paid
    assert admin.get(f"/r/{made['booking_id']}-0000000000").status_code == 404
    assert admin.get("/r/abc").status_code == 404


def test_a_pitch_can_wait_for_the_best_time_and_its_opens_are_counted(admin, monkeypatch):
    from app import prospects, reports
    from app.db import session
    from app.models import Prospect

    # the best time: the next Tuesday to Thursday, 10 in the morning in the UAE (06:00 UTC)
    friday = datetime(2026, 12, 18, 9, 0, tzinfo=timezone.utc)
    assert prospects.best_time(friday) == datetime(2026, 12, 22, 6, 0, tzinfo=timezone.utc)
    early_tuesday = datetime(2026, 12, 15, 3, 0, tzinfo=timezone.utc)
    assert prospects.best_time(early_tuesday) == datetime(2026, 12, 15, 6, 0, tzinfo=timezone.utc)

    with session() as db:
        p = Prospect(key="bluewave.test", niche="boats", name="Blue Wave", email="info@bluewave.test", website="https://bluewave.test")
        db.add(p)
        db.flush()
        pid = p.id
    sent = []
    monkeypatch.setattr(reports, "mail_ready", lambda *a, **k: True)
    monkeypatch.setattr(reports, "send_mail", lambda to, subject, html, company=None: sent.append((to, subject, html)) or True)
    r = admin.post(f"/admin/prospects/{pid}/email", json={"when": "best"}).json()
    assert r["ok"] and r["send_at"] and sent == []
    row = next(x for x in admin.get("/admin/prospects").json()["prospects"] if x["id"] == pid)
    assert row["send_at"] and not row["emailed_at"] and row["opens"] == 0

    with session() as db:
        assert prospects.send_due(db) == 0                           # not yet
        db.get(Prospect, pid).send_at = datetime(2020, 1, 1, tzinfo=timezone.utc)
    with session() as db:
        assert prospects.send_due(db) == 1
    with session() as db:
        assert prospects.send_due(db) == 0                           # once
    assert sent[0][0] == ["info@bluewave.test"] and "/o/" in sent[0][2]
    picture = sent[0][2].split('src="https://crm.test')[1].split('"')[0]
    assert admin.get(picture).headers["content-type"] == "image/gif"
    admin.get(picture)
    row = next(x for x in admin.get("/admin/prospects").json()["prospects"] if x["id"] == pid)
    assert row["opens"] == 2 and row["opened_at"] and row["status"] == "pitched" and row["send_at"] is None
    assert admin.get(f"/o/{pid}-0000.gif").status_code == 200          # a wrong picture link counts nothing
    assert next(x for x in admin.get("/admin/prospects").json()["prospects"] if x["id"] == pid)["opens"] == 2

    # taken out of the line before it goes
    with session() as db:
        q = Prospect(key="hotel.test", niche="hotel", name="Palm Hotel", email="gm@hotel.test")
        db.add(q)
        db.flush()
        qid = q.id
    assert admin.post(f"/admin/prospects/{qid}/email", json={"when": "best"}).json()["send_at"]
    assert admin.post(f"/admin/prospects/{qid}/email", json={"when": "cancel"}).json()["send_at"] is None
    assert len(sent) == 1


def test_the_dashboard_has_the_bell_and_the_new_buttons(admin):
    js = admin.get("/static/app.js").text
    for words in ("checkBell", "Waiting for your OK", "Send at the best time", "confirm_first", "Not available"):
        assert words in js
    make = make_company(admin, "Any Co", "travel")
    assert 'id="bell"' in owner_client(make["link"]).get("/app").text


def test_the_system_works_out_the_price_and_the_deposit(admin):
    out = make_company(admin, "Blue Wave Yachts", "boats")
    cid = out["id"]
    q = tool(admin, cid, "get_quote", item="55ft Yacht", quantity=3)
    assert q["ok"] and q["total"] == 2700 and q["deposit"] == 1350 and "900 per hour x 3 = AED 2,700" in q["say"] and "50%" in q["say"]
    assert "at least 2 hours" in tool(admin, cid, "get_quote", item="55ft Yacht", quantity=1)["problem"]
    assert not tool(admin, cid, "get_quote", item="zzzz")["ok"]
    owner = owner_client(out["link"])
    a = owner.get("/api/automation").json()["automation"]
    assert a["deposit_percent"] == 50 and a["alert_on"] is True
    a["deposit_percent"] = 0
    assert owner.put("/api/automation", json=a).status_code == 200
    assert "deposit" not in tool(admin, cid, "get_quote", item="Speed boat", quantity=2)
    hotel = make_company(admin, "Palm Hotel", "hotel")
    night = tool(admin, hotel["id"], "get_quote", item="Family suite", quantity=3)
    assert night["total"] == 2340 and "deposit" not in night


def test_an_email_campaign_goes_once_to_people_with_an_email_and_counts_who_opened(admin, monkeypatch):
    from app import jobs, reports

    out = make_company(admin, "Glow Salon", "salon")
    owner = owner_client(out["link"])
    body = {"channel": "email", "name": "Eid", "subject": "{name}, a gift from {business}", "body": "Hi {name},\n\nCome back to {business} <now>.", "when": "now"}
    assert owner.post("/api/campaigns", json=body).status_code == 409        # email is not set up
    sent = []
    monkeypatch.setattr(reports, "mail_ready", lambda *a, **k: True)
    monkeypatch.setattr(reports, "send_mail", lambda to, subject, html, company=None: sent.append((to, subject, html)) or True)
    people = owner.get("/api/contacts").json()["contacts"]
    owner.patch(f"/api/contacts/{people[0]['id']}", json={"name": people[0]["name"], "phone": people[0]["phone"], "email": "noura@mail.test"})
    owner.patch(f"/api/contacts/{people[1]['id']}", json={"name": people[1]["name"], "phone": people[1]["phone"], "email": "emma@mail.test"})
    owner.patch(f"/api/contacts/{people[1]['id']}", json={"no_marketing": True})
    assert owner.post("/api/campaigns/count", json={"channel": "email"}).json()["people"] == 1
    assert owner.post("/api/campaigns", json={**body, "body": "x"}).status_code == 422

    made = owner.post("/api/campaigns", json={**body, "when": "best"}).json()
    assert made["people"] == 1 and made["send_at"]
    assert jobs.run_automations()["campaign"] == 0 and sent == []              # it waits for its time
    now = owner.post("/api/campaigns", json=body).json()
    assert now["send_at"] is None
    assert jobs.run_automations()["campaign"] == 1 and jobs.run_automations()["campaign"] == 0
    to, subject, html = sent[0]
    first = people[0]["name"].split()[0]
    assert to == ["noura@mail.test"] and subject == f"{first}, a gift from Glow Salon" and "&lt;now&gt;" in html and "Reply STOP" in html
    picture = html.split('src="https://crm.test')[1].split('"')[0]
    admin.get(picture)
    admin.get(picture)                                                         # the same person twice is one open
    row = next(c for c in owner.get("/api/campaigns").json()["campaigns"] if c["id"] == now["id"])
    assert (row["channel"], row["sent"], row["opens"], row["status"]) == ("email", 1, 1, "done")
    assert admin.get("/oc/1-0000.gif").status_code == 200


def test_the_receipt_is_sent_to_the_customer_and_owners_get_an_alert(admin, monkeypatch):
    import time

    from app import reports
    out = make_company(admin, "Sea Tours", "travel", demo=False, email="boss@seatours.test")
    cid = out["id"]
    sent = []
    monkeypatch.setattr(reports, "mail_ready", lambda *a, **k: True)
    monkeypatch.setattr(reports, "send_mail", lambda to, subject, html, company=None: sent.append((to, subject, html)) or True)
    company = company_row(cid)
    day = open_day(company, 2).isoformat()
    first = tool(admin, cid, "check_availability", day=day)["open_times"][0]
    made = tool(admin, cid, "book", name="Lucas Meyer", phone="0505550155", day=day, time=first, service="Evening desert safari", email="lucas@mail.test")
    assert made["waiting"]
    for _ in range(40):
        if sent:
            break
        time.sleep(0.05)
    assert sent and sent[0][0] == ["boss@seatours.test"] and sent[0][1].startswith("Waiting for your OK") and "/app" in sent[0][2]

    # the summary goes by email when there is no WhatsApp and no chat
    assert admin.post(f"/admin/companies/{cid}/open", json={}).status_code == 200     # the admin looks at this company
    r = admin.post(f"/api/bookings/{made['booking_id']}/receipt/send", json={})
    assert r.status_code == 200 and r.json()["told"] == "email"
    assert sent[-1][0] == ["lucas@mail.test"] and "/r/" in sent[-1][2] and "booking summary" in sent[-1][1]
    page = sent[-1][2].split('href="https://crm.test')[1].split('"')[0]
    assert "Sea Tours" in admin.get(page).text


def test_the_dashboard_has_the_rest_of_the_buttons(admin):
    js = admin.get("/static/app.js").text
    for words in ("New email campaign", "Send receipt", "deposit_percent", "alert_on", "Notification.requestPermission"):
        assert words in js


def test_demo_visits_are_recorded_and_the_admin_dashboard_shows_them(admin):
    from app import visits
    from app.main import app
    from starlette.testclient import TestClient

    chrome = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    phone = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1"
    assert (visits.browser(chrome), visits.system(chrome), visits.device(chrome)) == ("Chrome", "Windows", "Computer")
    assert (visits.browser(phone), visits.system(phone), visits.device(phone)) == ("Safari", "iPhone", "Phone")
    assert visits.public_ip("8.8.8.8") and not visits.public_ip("192.168.1.4") and not visits.public_ip("testclient")

    out = make_company(admin, "Marina Smile", "clinic", email="dr@marinasmile.test")
    slug = next(c["slug"] for c in admin.get("/admin/companies").json()["companies"] if c["id"] == out["id"])
    admin.get(f"/api/public/business/{slug}")                                   # the admin looking: not a visit
    assert admin.get("/admin/records").json()["totals"]["visits"] == 0

    guest = TestClient(app, base_url="https://testserver", headers={"User-Agent": chrome, "Accept-Language": "en-GB,en;q=0.9"})
    assert guest.get(out["link"].replace("https://crm.test", ""), follow_redirects=False).status_code == 303
    guest.get(f"/api/public/business/{slug}")
    guest.get(f"/api/public/business/{slug}")                                   # again within half an hour: the same visit
    mobile = TestClient(app, base_url="https://testserver", headers={"User-Agent": phone})
    mobile.get(f"/api/public/business/{slug}")
    bot = TestClient(app, base_url="https://testserver", headers={"User-Agent": "WhatsApp/2.23 preview"})
    bot.get(f"/api/public/business/{slug}")
    real = make_company(admin, "Real Co", "salon", demo=False, email="own@real.test")
    real_slug = next(c["slug"] for c in admin.get("/admin/companies").json()["companies"] if c["id"] == real["id"])
    guest.get(f"/api/public/business/{real_slug}")                              # a real company's page is not tracked

    d = admin.get("/admin/records?days=7").json()
    assert d["totals"]["visits"] == 3 and d["totals"]["visitors"] == 2 and d["totals"]["demos_opened"] == 1 and d["totals"]["companies"] == 1
    assert len(d["labels"]) == 7 and d["series"]["visits"][-1] == 3 and sum(d["series"]["demos"]) == 1
    page = next(v for v in d["visits"] if v["kind"] == "page" and v["device"] == "Computer")
    assert page["hits"] == 2 and page["browser"] == "Chrome" and page["system"] == "Windows" and page["language"] == "en-GB"
    assert page["company"] == "Marina Smile" and page["email"] == "dr@marinasmile.test"
    assert {v["kind"] for v in d["visits"]} == {"dashboard", "page"}
    assert {"label": "Chrome", "count": 2} in d["top"]["browsers"] and {"label": "Phone, iPhone", "count": 1} in d["top"]["devices"]
    row = next(x for x in d["demos"] if x["name"] == "Marina Smile")
    assert row["visits"] == 3 and row["email"] == "dr@marinasmile.test" and row["told"] == []
    assert guest.get("/admin/records").status_code == 403                       # only the platform admin
    js = admin.get("/static/app.js").text
    assert "PAGES.records = " in js and "barChart" in js and "@keyframes rise" in admin.get("/static/ui.css").text
