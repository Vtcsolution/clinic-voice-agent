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
    monkeypatch.setattr(reports, "mail_ready", lambda: True)
    monkeypatch.setattr(reports, "send_mail", lambda to, subject, html: sent.append((to, subject, html)) or True)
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
