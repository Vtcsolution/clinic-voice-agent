"""The parts that bring leads in and keep them moving by themselves: ads, portals, missed calls,
follow-ups, reviews, invitations back, campaigns, plans, rentals, payments, and the demo page."""

import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone

import pytest

from test_app import (WA_SECRET, FakeModel, admin, company_row, env, make_company, open_day, owner_client, signed, tool,  # noqa: F401
                      wa_body, wa_post)


@pytest.fixture()
def wa(monkeypatch):
    """WhatsApp that sends nowhere and remembers what it was asked to send. It is always daytime."""
    from app import automation, whatsapp

    sent = []
    monkeypatch.setattr(whatsapp, "_post", lambda company, body: (sent.append(body) or (True, f"wamid.out{len(sent)}")))
    monkeypatch.setattr(automation, "daytime", lambda company: True)
    return sent


def connect(owner, pid):
    assert owner.put("/api/settings/whatsapp", json={"phone_number_id": pid, "token": "tok", "template": "booking_reminder"}).status_code == 200


def automate(owner, **changes):
    a = owner.get("/api/automation").json()["automation"]
    a.update(changes)
    r = owner.put("/api/automation", json=a)
    assert r.status_code == 200, r.text


def meta_post(client, body, secret=WA_SECRET):
    raw = json.dumps(body).encode()
    sig = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return client.post("/meta/webhook", content=raw, headers={"X-Hub-Signature-256": sig, "Content-Type": "application/json"})


def person(owner, q):
    found = owner.get(f"/api/contacts?q={q}").json()["contacts"]
    assert found, f"no contact for {q}"
    return owner.get(f"/api/contacts/{found[0]['id']}").json()


def in_db(fn):
    from app.db import session

    with session() as db:
        return fn(db)


def past():
    return datetime.now(timezone.utc) - timedelta(minutes=5)


def templates(sent):
    return [(b["to"], b["template"]["name"]) for b in sent if b.get("type") == "template"]


def texts(sent):
    return [(b["to"], b["text"]["body"]) for b in sent if b.get("type") == "text"]


# ------------------------------------------------------------------ leads from ads

def test_a_meta_lead_form_becomes_a_lead_is_answered_at_once_and_followed_up_until_stop(admin, wa, monkeypatch):
    out = make_company(admin, "Ad Homes", "real_estate")
    owner = owner_client(out["link"])
    connect(owner, "555001")
    assert owner.put("/api/settings/meta", json={"page_id": "777001", "ig_id": "888001", "token": "page-token"}).status_code == 200
    steps = [{"hours": 24, "text": "Still looking, {name}?", "template": "follow_1"}, {"hours": 72, "text": "Last note", "template": "follow_2"}]
    automate(owner, lead_template="new_lead", followups=steps)
    from app import channels, jobs
    from app.models import Contact

    asked = []

    def graph(method, path, token, **kw):
        asked.append((method, path, token))
        return True, {"ad_id": "AD9", "ad_name": "2 bed video", "campaign_name": "Marina Offer", "platform": "fb", "field_data": [
            {"name": "full_name", "values": ["Hessa Ali"]}, {"name": "phone_number", "values": ["+971507001001"]},
            {"name": "email", "values": ["hessa@example.com"]}, {"name": "budget", "values": ["2M"]}]}

    monkeypatch.setattr(channels, "graph", graph)
    body = {"object": "page", "entry": [{"id": "777001", "changes": [{"field": "leadgen", "value": {"page_id": "777001", "leadgen_id": "L1", "ad_id": "AD9"}}]}]}
    assert meta_post(admin, body, secret="wrong").status_code == 401
    assert meta_post(admin, body).status_code == 200
    assert asked == [("GET", "L1", "page-token")]
    p = person(owner, "Hessa")
    c = p["contact"]
    assert c["phone"] == "+971507001001" and c["source"] == "ad" and c["ad"] == "Marina Offer / 2 bed video" and c["followups_running"]
    assert "budget: 2M" in c["interest"]
    assert templates(wa) == [("971507001001", "new_lead")]   # a first message can only be a template
    # the first follow-up goes out when it is due
    in_db(lambda db: setattr(db.get(Contact, c["id"]), "nurture_next_at", past()))
    assert jobs.run_automations()["followups"] == 1
    assert templates(wa)[-1] == ("971507001001", "follow_1")
    # she writes STOP: a quick answer, and nothing more is ever sent
    connected = wa_post(admin, wa_body("555001", "971507001001", "Stop", msg_id="wamid.stop", name="Hessa"))
    assert connected.status_code == 200
    assert "will not get offers" in texts(wa)[-1][1]
    c = person(owner, "Hessa")["contact"]
    assert c["no_marketing"] and not c["followups_running"]
    in_db(lambda db: setattr(db.get(Contact, c["id"]), "nurture_next_at", past()))
    before = len(wa)
    assert jobs.run_automations()["followups"] == 0 and len(wa) == before
    # the token is never shown back
    assert "page-token" not in json.dumps(owner.get("/api/settings").json())


def test_a_click_to_whatsapp_ad_is_remembered_and_its_cost_per_lead_is_worked_out(admin, wa):
    out = make_company(admin, "Click Salon", "salon")
    owner = owner_client(out["link"])
    connect(owner, "555002")
    body = wa_body("555002", "971507002002", "Hi, how much is the offer?", msg_id="wamid.ad1", name="Dana")
    body["entry"][0]["changes"][0]["value"]["messages"][0]["referral"] = {"source_id": "AD77", "headline": "Eid glow offer", "source_type": "ad"}
    assert wa_post(admin, body).status_code == 200
    c = person(owner, "Dana")["contact"]
    assert c["source"] == "ad" and c["ad"] == "Eid glow offer"
    ads = owner.get("/api/sources").json()["ads"]
    assert [(a["name"], a["leads"], a["cost_per_lead"]) for a in ads] == [("Eid glow offer", 1, 0)]
    assert owner.put("/api/sources/spend", json={"key": ads[0]["key"], "spend": 240}).status_code == 200
    row = owner.get("/api/sources").json()["ads"][0]
    assert row["spend"] == 240 and row["cost_per_lead"] == 240
    assert any(s["name"] == "Meta ads" for s in owner.get("/api/sources").json()["sources"])


def test_a_website_form_posts_leads_and_robots_are_dropped(admin):
    out = make_company(admin, "Form Clinic", "clinic")
    owner = owner_client(out["link"])
    address = owner.get("/api/settings").json()["lead_webhook"]
    assert address.startswith("https://crm.test/leads/")
    path = address.replace("https://crm.test", "")
    r = admin.post(path, json={"name": "Yousef Karim", "phone": "050 700 3003", "message": "Teeth whitening price?", "source": "Website form"})
    assert r.status_code == 200 and r.headers["access-control-allow-origin"] == "*"
    p = person(owner, "Yousef")
    assert p["contact"]["source"] == "form" and p["contact"]["interest"] == "Teeth whitening price?"
    # WhatsApp is not connected, so the team is told to contact them now
    assert any("New lead from Website form" in t["title"] for t in p["tasks"])
    assert admin.post(path, json={"name": "Bot", "phone": "0507003004", "website": "http://x"}).json() == {"ok": True}
    assert owner.get("/api/contacts?q=Bot").json()["contacts"] == []
    assert admin.post(path, json={"name": "No way to reach"}).status_code == 422
    assert admin.post("/leads/not-a-real-key-000", json={"phone": "0507003005"}).status_code == 404


def test_portal_lead_emails_are_read_into_leads(admin, wa):
    from app import leads
    from app.models import Company
    from app.security import encrypt

    mail = ("New enquiry from Property Finder\nName: Khalid Noor\nPhone: +971 50 444 5566\nEmail: khalid@example.com\n"
            "Message: Is the 2 bed in Marina still available?\nReference: PF-1234\n")
    lead = leads.parse_email("Property Finder <noreply@propertyfinder.ae>", "New lead for your listing", mail)
    assert lead["name"] == "Khalid Noor" and lead["phone"] == "+971 50 444 5566" and lead["email"] == "khalid@example.com"
    assert lead["portal"] == "Property Finder" and "PF-1234" in lead["message"] and "Marina" in lead["message"]
    page = "<table><tr><td>Client name</td></tr><tr><td>Sara Odeh</td></tr><tr><td>Mobile</td></tr><tr><td>0551234567</td></tr></table>"
    assert leads.parse_email("leads@bayut.com", "Bayut lead", page)["name"] == "Sara Odeh"
    assert leads.parse_email("news@shop.com", "Big sale", "Buy now, 50% off everything") is None

    out = make_company(admin, "Portal Homes", "real_estate")
    owner = owner_client(out["link"])
    raw = f"From: Property Finder <noreply@propertyfinder.ae>\r\nSubject: New lead\r\nContent-Type: text/plain\r\n\r\n{mail}".encode()

    class Box:
        def __init__(self, host, port):
            self.host = host

        def login(self, user, password):
            assert (user, password) == ("leads@portal.test", "app-pass")

        def select(self, name):
            return "OK", [b"1"]

        def search(self, charset, what):
            assert what == "UNSEEN"
            return "OK", [b"1"]

        def fetch(self, num, what):
            return "OK", [(b"1 (RFC822 {300}", raw), b")"]

        def logout(self):
            pass

    def read(db):
        c = db.get(Company, out["id"])
        c.imap_host, c.imap_user, c.imap_password = "imap.portal.test", "leads@portal.test", encrypt("app-pass")
        return leads.read_mailbox(db, c, imap=Box)

    assert in_db(read) == 1
    c = person(owner, "Khalid")["contact"]
    assert c["source"] == "portal" and c["phone"] == "+971504445566"
    # an odd server name is refused before anything is tried
    assert owner.put("/api/settings/mailbox", json={"host": "localhost", "user": "a", "password": "b"}).status_code == 422


# ------------------------------------------------------------------ missed calls

def test_a_missed_call_gets_a_whatsapp_message(admin, wa):
    out = make_company(admin, "Missed Clinic", "clinic")
    owner = owner_client(out["link"])
    connect(owner, "555003")
    automate(owner, missed_template="missed_call")
    call = {"call_id": "call_m1", "call_type": "phone_call", "direction": "inbound", "from_number": "+971507004004",
            "start_timestamp": 1_800_000_000_000, "retell_llm_dynamic_variables": {"company_id": str(out["id"])}}
    signed(admin, "/voice/webhook", {"event": "call_started", "call": call})
    call |= {"end_timestamp": 1_800_000_003_000, "transcript": "", "disconnection_reason": "user_hangup"}
    for _ in range(2):
        signed(admin, "/voice/webhook", {"event": "call_ended", "call": call})
    assert templates(wa) == [("971507004004", "missed_call")]
    p = person(owner, "971507004004")
    assert any("Missed call" in a["text"] for a in p["timeline"])


# ------------------------------------------------------------------ after the visit

def book_and_finish(owner, cid, name, phone, what):
    from app import schedule
    from app.models import Company

    def make(db):
        c = db.get(Company, cid)
        d = open_day(c, 1)
        for start, _ in schedule.spans(c, d):
            for minute in range(start, start + 240, c.slot_minutes):
                made = schedule.book(db, c, name=name, phone=phone, day=d.isoformat(), time_text=f"{minute // 60:02d}:{minute % 60:02d}", what=what)
                if made["ok"]:
                    return made["booking_id"]
        raise AssertionError("no free slot")

    booking = in_db(make)
    assert owner.post(f"/api/bookings/{booking}/done", json={}).status_code == 200
    return booking


def test_reviews_happy_people_get_the_link_unhappy_people_get_a_manager(admin, wa):
    from app import jobs
    from app.models import Appointment

    out = make_company(admin, "Glow Salon", "salon")
    owner = owner_client(out["link"])
    connect(owner, "555004")
    automate(owner, review_on=True, review_url="https://g.page/r/glow/review", review_template="how_was_it")
    assert owner.put("/api/automation", json={**owner.get("/api/automation").json()["automation"], "review_url": "http://not-safe"}).status_code == 422
    for name, phone, stars in (("Layla Happy", "0507005001", "5"), ("Rana Sad", "0507005002", "2")):
        booking = book_and_finish(owner, out["id"], name, phone, "Classic facial")
        assert in_db(lambda db: db.get(Appointment, booking).review_at) is not None
        in_db(lambda db: setattr(db.get(Appointment, booking), "review_at", past()))
        assert jobs.run_automations()["reviews"] == 1
        assert jobs.run_automations()["reviews"] == 0
        number = "971" + phone[1:]
        assert templates(wa)[-1] == (number, "how_was_it")
        assert wa_post(admin, wa_body("555004", number, stars, msg_id=f"wamid.r{stars}", name=name)).status_code == 200
    happy, sad = person(owner, "Layla"), person(owner, "Rana")
    assert happy["contact"]["rating"] == 5 and happy["contact"]["visits"] == 1
    said = dict(texts(wa))
    assert "https://g.page/r/glow/review" in said["971507005001"] and "manager" in said["971507005002"]
    assert any("Unhappy visit (2/5)" in t["title"] for t in sad["tasks"])
    r = owner.get("/api/results").json()
    assert r["ratings"] == 2 and r["rating"] == 3.5


def test_people_are_invited_back_when_their_next_visit_is_due(admin, wa):
    from app import jobs
    from app.models import Appointment

    out = make_company(admin, "Recall Clinic", "clinic")
    owner = owner_client(out["link"])
    connect(owner, "555005")
    automate(owner, recall_template="come_back")
    item = [i for i in owner.get("/api/items").json()["items"] if "clean" in i["title"].lower()][0]
    saved = owner.put(f"/api/items/{item['id']}", json={**{k: item[k] for k in ("title", "price", "price_note", "category", "minutes", "details", "active")},
                                                       "recall_days": 180})
    assert saved.status_code == 200
    booking = book_and_finish(owner, out["id"], "Huda Salem", "0507006006", item["title"])
    due = in_db(lambda db: db.get(Appointment, booking).recall_at)
    assert due is not None and 179 <= (due.replace(tzinfo=timezone.utc) - datetime.now(timezone.utc)).days <= 180
    assert jobs.run_automations()["recalls"] == 0   # not yet
    in_db(lambda db: setattr(db.get(Appointment, booking), "recall_at", past()))
    assert jobs.run_automations()["recalls"] == 1
    last = [b for b in wa if b.get("type") == "template"][-1]
    assert last["template"]["name"] == "come_back"
    assert [p["text"] for p in last["template"]["components"][0]["parameters"]] == ["Huda", item["title"], "Recall Clinic"]


def test_yes_to_a_reminder_confirms_the_booking(admin, wa):
    from app import schedule
    from app.models import Appointment, Company

    out = make_company(admin, "Yes Clinic", "clinic")
    owner = owner_client(out["link"])
    connect(owner, "555006")

    def make(db):
        c = db.get(Company, out["id"])
        d = open_day(c, 1)
        start = schedule.spans(c, d)[0][0] + 120
        made = schedule.book(db, c, name="Omar Zaid", phone="0507007007", day=d.isoformat(), time_text=f"{start // 60:02d}:{start % 60:02d}", what="check-up")
        assert made["ok"], made
        db.get(Appointment, made["booking_id"]).reminder_status = "sent"
        return made["booking_id"]

    booking = in_db(make)
    assert wa_post(admin, wa_body("555006", "971507007007", "Yes", msg_id="wamid.yes", name="Omar")).status_code == 200
    assert in_db(lambda db: db.get(Appointment, booking).reminder_status) == "confirmed"
    assert "you are confirmed" in texts(wa)[-1][1]


def test_cancelling_a_near_booking_tells_the_team_the_slot_is_free(admin):
    out = make_company(admin, "Slot Salon", "salon")
    owner = owner_client(out["link"])
    week = owner.get("/api/calendar").json()
    near = [b for d in week["days"] for b in d["bookings"] if b["status"] == "booked"]
    if not near:
        pytest.skip("no sample booking this week")
    owner.post(f"/api/bookings/{near[0]['id']}/cancelled", json={})
    titles = [t["title"] for t in owner.get("/api/tasks").json()["open"]]
    company = company_row(out["id"])
    from app import schedule

    soon = datetime.fromisoformat(near[0]["day"]).date() <= (schedule.now(company) + timedelta(days=2)).date()
    assert any("A slot opened" in t for t in titles) == soon


# ------------------------------------------------------------------ campaigns

def test_a_campaign_goes_to_the_chosen_people_and_never_to_those_who_said_stop(admin, wa):
    from app import jobs

    out = make_company(admin, "Blast Homes", "real_estate")
    owner = owner_client(out["link"])
    assert owner.post("/api/campaigns", json={"name": "Eid", "template": "eid_offer"}).status_code == 409   # WhatsApp first
    connect(owner, "555007")
    everyone = owner.get("/api/contacts").json()["contacts"]
    owner.patch(f"/api/contacts/{everyone[0]['id']}", json={"no_marketing": True})
    assert owner.post("/api/campaigns/count", json={}).json()["people"] == len(everyone) - 1
    hot = owner.post("/api/campaigns/count", json={"lead_status": "hot"}).json()["people"]
    assert 0 < hot < len(everyone)
    made = owner.post("/api/campaigns", json={"name": "Eid offer", "template": "eid_offer", "language": "en", "segment": {}}).json()
    assert made["people"] == len(everyone) - 1
    assert jobs.run_automations()["campaign"] == len(everyone) - 1
    assert jobs.run_automations()["campaign"] == 0
    sent_to = {to for to, name in templates(wa) if name == "eid_offer"}
    assert len(sent_to) == len(everyone) - 1 and everyone[0]["phone"].lstrip("+") not in sent_to
    row = owner.get("/api/campaigns").json()["campaigns"][0]
    assert (row["status"], row["sent"], row["failed"]) == ("done", len(everyone) - 1, 0)


# ------------------------------------------------------------------ plans

def test_plans_limit_the_ai_and_the_team_and_end_when_not_paid(admin):
    from app import chat
    from app.models import Company

    out = make_company(admin, "Paying Clinic", "clinic", demo=False, email="owner@paying.test")
    owner = owner_client(out["link"])
    cid = out["id"]
    assert owner.get("/api/plan").json()["plan"]["key"] == "trial"
    tomorrow = (datetime.now(timezone.utc) + timedelta(days=30)).date().isoformat()
    assert admin.post(f"/admin/companies/{cid}/plan", json={"plan": "gold"}).status_code == 422
    assert admin.post(f"/admin/companies/{cid}/plan", json={"plan": "starter", "paid_until": tomorrow}).status_code == 200
    plan = owner.get("/api/plan").json()
    assert plan["plan"]["key"] == "starter" and plan["plan"]["limits"]["users"] == 2 and len(plan["plans"]) == 3
    assert owner.post("/api/team", json={"name": "Nurse One", "email": "one@paying.test", "role": "staff"}).status_code == 200
    assert owner.post("/api/team", json={"name": "Nurse Two", "email": "two@paying.test", "role": "staff"}).status_code == 409

    def ask(db, words):
        c = db.get(Company, cid)
        conv = chat.conversation(db, c, "web", words + "-" + "v" * 30)
        chat.add(db, conv, "customer", "Do you take Daman?")
        return chat.answer(db, c, conv, client=FakeModel([("text", "Yes, we take Daman.")])).text

    assert in_db(lambda db: ask(db, "paid")) == "Yes, we take Daman."
    # the paid-until day passed: the AI stops, people can still answer by hand
    assert admin.post(f"/admin/companies/{cid}/plan", json={"plan": "starter", "paid_until": "2020-01-31"}).status_code == 200
    ended = owner.get("/api/plan").json()["plan"]
    assert ended["key"] == "ended" and not ended["chats_ok"] and not ended["calls_ok"]
    assert "team will reply" in in_db(lambda db: ask(db, "ended"))
    assert [c["plan"] for c in admin.get("/admin/companies").json()["companies"] if c["id"] == cid] == ["ended"]


# ------------------------------------------------------------------ car rental by dates, deposits, the calendar feed

def test_a_car_is_rented_for_dates_once_and_the_booking_is_in_the_calendar_feed(admin):
    out = make_company(admin, "Drive Rentals", "cars")
    owner = owner_client(out["link"])
    cid = out["id"]
    company = company_row(cid)
    from app import schedule

    today = schedule.now(company).date()
    a, b, c = (today + timedelta(days=n) for n in (3, 6, 5))
    free = tool(admin, cid, "check_rental", car="Attrage", from_day=a.isoformat(), to_day=b.isoformat())
    assert free["ok"] and free["days"] == 3 and "AED 267 for 3 days" in free["price"]
    made = tool(admin, cid, "book_rental", name="Tariq Aziz", phone="0507008008", car="Attrage", from_day=a.isoformat(), to_day=b.isoformat())
    assert made["ok"] and "Pick-up at 10 AM" in made["say"]
    again = tool(admin, cid, "book_rental", call_id="call_2", name="Other Person", phone="0507008009", car="Attrage", from_day=c.isoformat(),
                 to_day=(b + timedelta(days=2)).isoformat())
    assert not again["ok"] and "taken" in again["problem"] and any("Range Rover" in x["car"] for x in again["free_cars"])
    after = tool(admin, cid, "book_rental", call_id="call_3", name="Other Person", phone="0507008009", car="Attrage", from_day=b.isoformat(),
                 to_day=(b + timedelta(days=2)).isoformat())
    assert after["ok"]   # the day it comes back, the next renter can take it
    assert tool(admin, cid, "check_rental", car="Attrage", from_day=b.isoformat(), to_day=a.isoformat())["ok"] is False
    p = person(owner, "Tariq")
    assert p["contact"]["value"] == 267 and p["contact"]["lead_status"] == "hot"
    feed = owner.get("/api/settings").json()["calendar_feed"]
    ics = admin.get(feed.replace("https://crm.test", ""))
    assert ics.status_code == 200 and ics.headers["content-type"].startswith("text/calendar")
    assert f"DTSTART;VALUE=DATE:{a:%Y%m%d}" in ics.text and f"DTEND;VALUE=DATE:{b + timedelta(days=1):%Y%m%d}" in ics.text
    assert "Tariq Aziz: Rental: Mitsubishi Attrage" in ics.text and "TZID=Asia/Dubai" in ics.text
    assert admin.get("/cal/" + "x" * 24 + ".ics").status_code == 404


def test_the_payment_link_is_sent_and_the_deposit_is_tracked(admin, wa):
    out = make_company(admin, "Deposit Salon", "salon")
    owner = owner_client(out["link"])
    cid = out["id"]
    connect(owner, "555008")
    assert "no online payment" in tool(admin, cid, "send_payment_link", phone="0507009009")["problem"].lower()
    automate(owner, payment_link="https://pay.example.com/deposit")
    wa_post(admin, wa_body("555008", "971507009009", "Can I book a Moroccan bath?", msg_id="wamid.dep", name="Salma"))
    company = company_row(cid)
    day = open_day(company, 2).isoformat()
    slot = tool(admin, cid, "check_availability", day=day, service="Moroccan bath")
    made = tool(admin, cid, "book", name="Salma Noor", phone="0507009009", day=day, time=slot["open_times"][0], service="Moroccan bath")
    assert made["ok"], made
    sent = tool(admin, cid, "send_payment_link", phone="0507009009")
    assert sent["ok"] and "WhatsApp" in sent["say"]
    assert "https://pay.example.com/deposit" in texts(wa)[-1][1]
    rows = [b for b in person(owner, "Salma")["bookings"] if b["status"] == "booked"]
    assert rows[0]["deposit"] == "requested"
    assert owner.post(f"/api/bookings/{rows[0]['id']}/deposit/paid", json={}).status_code == 200
    assert [b for b in person(owner, "Salma")["bookings"] if b["id"] == rows[0]["id"]][0]["deposit"] == "paid"
    assert owner.post(f"/api/bookings/{rows[0]['id']}/deposit/free", json={}).status_code == 404


# ------------------------------------------------------------------ Messenger and Instagram

def test_messenger_and_instagram_messages_land_in_the_inbox_and_are_answered(admin, monkeypatch):
    out = make_company(admin, "Social Salon", "salon")
    owner = owner_client(out["link"])
    assert owner.put("/api/settings/meta", json={"page_id": "777002", "ig_id": "888002", "token": "page-token-2"}).status_code == 200
    other = owner_client(make_company(admin, "Copy Salon", "salon")["link"])
    assert other.put("/api/settings/meta", json={"page_id": "777002", "token": "x"}).status_code == 409   # one page, one business
    from app import channels

    out_box = []
    monkeypatch.setattr(channels, "graph", lambda method, path, token, **kw: (out_box.append((path, token, kw["json"])) or (True, {"message_id": "mid.out"})))
    page = {"object": "page", "entry": [{"id": "777002", "messaging": [{"sender": {"id": "PSID-1"}, "recipient": {"id": "777002"},
                                                                        "message": {"mid": "mid.1", "text": "How much is a gel manicure?"}}]}]}
    assert meta_post(admin, page).status_code == 200
    assert meta_post(admin, page).status_code == 200   # sent twice by Meta: kept once
    insta = {"object": "instagram", "entry": [{"id": "888002", "messaging": [{"sender": {"id": "IG-1"}, "recipient": {"id": "888002"},
                                                                              "message": {"mid": "mid.2", "text": "Are you open Friday?"}}]}]}
    assert meta_post(admin, insta).status_code == 200
    assert [(path, token, body["recipient"]["id"]) for path, token, body in out_box] == [("me/messages", "page-token-2", "PSID-1"), ("me/messages", "page-token-2", "IG-1")]
    inbox = owner.get("/api/inbox").json()["conversations"]
    by = {c["channel"]: c for c in inbox}
    assert by["messenger"]["channel_name"] == "Messenger" and by["instagram"]["channel_name"] == "Instagram" and by["messenger"]["can_write"]
    msgs = owner.get(f"/api/inbox/{by['messenger']['id']}").json()["messages"]
    assert [m["role"] for m in msgs] == ["customer", "ai"] and msgs[1]["status"] == "sent"
    assert owner.post(f"/api/inbox/{by['messenger']['id']}/send", json={"text": "A gel manicure is AED 120."}).status_code == 200
    assert out_box[-1][2]["message"]["text"] == "A gel manicure is AED 120."


# ------------------------------------------------------------------ a new listing finds its buyers

def test_a_new_listing_is_matched_to_the_leads_waiting_for_it(admin):
    out = make_company(admin, "Match Homes", "real_estate")
    owner = owner_client(out["link"])
    made = owner.post("/api/items", json={"title": "2 bed, Marina Gate, sea view", "price": 2_000_000, "category": "Apartment",
                                          "details": {"purpose": "sale", "area": "Dubai Marina", "bedrooms": "2"}}).json()
    assert made["matches"] >= 1
    waiting = owner.get(f"/api/items/{made['id']}/matches").json()["contacts"]
    assert "Ahmed Al Mansoori" in [c["name"] for c in waiting]
    assert any("fits" in t["title"] and "Ahmed" in t["title"] for t in owner.get("/api/tasks").json()["open"])
    far = owner.post("/api/items", json={"title": "Studio in Ajman", "price": 20_000, "price_note": "per year",
                                         "details": {"purpose": "rent", "area": "Ajman", "bedrooms": "0"}}).json()
    assert far["matches"] == 0


# ------------------------------------------------------------------ the demo page for ads, and reading a website

def test_a_visitor_from_an_ad_makes_their_own_demo_and_becomes_your_lead(admin):
    from app.routes import public

    public.demo_limit.hits.clear()
    assert "Make my demo" in admin.get("/demo").text
    form = {"business": "Pearl Dental", "niche": "clinic", "name": "Dr. Faisal", "phone": "050 700 1010", "email": "faisal@pearl.test", "ad": "Dentists March"}
    out = admin.post("/demo/start", json=form)
    assert out.status_code == 200 and out.headers["access-control-allow-origin"] == "*"
    out = out.json()
    assert out["page"] == "https://crm.test/c/pearl-dental"
    theirs = owner_client(out["link"])
    me = theirs.get("/auth/me").json()
    assert me["company"]["name"] == "Pearl Dental" and me["company"]["is_demo"] and me["user"]["email"] == "faisal@pearl.test"
    assert theirs.get("/api/plan").json()["plan"]["key"] == "demo"
    # ... and they are a lead in your own workspace, with the ad that brought them
    companies = admin.get("/admin/companies").json()["companies"]
    house = [c for c in companies if c["niche"] == "Other services"]
    assert len(house) == 1 and not house[0]["is_demo"] and house[0]["contacts"] == 1
    admin.post(f"/admin/companies/{house[0]['id']}/open", json={})
    lead = person(admin, "Faisal")
    assert lead["contact"]["phone"] == "+971507001010" and lead["contact"]["source"] == "ad" and lead["contact"]["ad"] == "Dentists March"
    assert "pearl-dental" in lead["contact"]["interest"] and lead["contact"]["details"]["company"] == "Pearl Dental"
    admin.post("/admin/close", json={})
    # a second demo uses the same workspace of yours; a robot gets nothing; too many are stopped
    assert admin.post("/demo/start", json={**form, "business": "Robot Co", "website": "http://spam"}).json()["link"] == "https://crm.test/"
    assert admin.post("/demo/start", json={**form, "niche": "bakery"}).status_code == 422
    for n in range(3):
        assert admin.post("/demo/start", json={**form, "business": f"Clinic {n}", "phone": f"05070020{n:02d}", "email": ""}).status_code == 200
    assert admin.post("/demo/start", json={**form, "business": "One too many"}).status_code == 429
    companies = admin.get("/admin/companies").json()["companies"]
    assert len([c for c in companies if c["niche"] == "Other services"]) == 1 and not any(c["name"] == "Robot Co" for c in companies)


def test_a_business_website_is_read_into_its_services_hours_and_facts(admin, monkeypatch):
    from app import site_import
    from app.models import Company, Item

    for bad in ("http://127.0.0.1:8300/admin", "http://localhost/", "ftp://example.com", "http://169.254.169.254/latest"):
        with pytest.raises(ValueError):
            site_import.fetch(bad)
    out = make_company(admin, "Site Salon", "salon")
    page = "<html><script>var x = 1</script><body><h1>Site Salon</h1>" + "<p>We do hair, nails and skin in Jumeirah. Open every day.</p>" * 12 + "</body></html>"
    monkeypatch.setattr(site_import, "fetch", lambda url: page)
    found = {"address": "Shop 4, Jumeirah Beach Road", "hours": {"0": [["10:00", "20:00"]], "9": [["10:00", "20:00"]]}, "people": ["Rita", "Joy"],
             "knowledge": "Parking is free behind the shop.",
             "items": [{"title": "Keratin treatment", "price": "900", "minutes": 150, "category": "Hair", "price_note": "from", "details": {"for": "ladies", "x": "y"}},
                       {"title": "", "price": 5}, {"title": "Pedicure", "price": "abc"}]}
    model = FakeModel([("text", "Here it is:\n" + json.dumps(found))])

    def read(db):
        c = db.get(Company, out["id"])
        got = site_import.read_into(db, c, "sitesalon.ae", client=model)
        db.flush()
        return got, c.address, c.hours, c.resources, c.knowledge, [(i.title, i.price, i.minutes, i.price_note, i.details) for i in db.query(Item).filter(Item.company_id == c.id)]

    got, address, hours, people, knowledge, items = in_db(read)
    assert got == {"items": 2, "hours": True, "people": 2, "knowledge": True, "pages": 1}
    assert address == "Shop 4, Jumeirah Beach Road" and hours == {"0": [["10:00", "20:00"]]} and people == ["Rita", "Joy"] and "Parking" in knowledge
    assert items == [("Keratin treatment", 900, 150, "from", {"for": "ladies"}), ("Pedicure", 0, 0, "", {})]
    assert "var x" not in model.seen[0]["messages"][0]["content"] and "Jumeirah" in model.seen[0]["messages"][0]["content"]
    # without the AI key the button says why
    owner = owner_client(out["link"])
    assert owner.post("/api/settings/website", json={"url": "sitesalon.ae"}).status_code == 409


# ------------------------------------------------------------------ results, Arabic, pages

def test_results_count_what_the_ai_did(admin):
    out = make_company(admin, "Result Clinic", "clinic")
    owner = owner_client(out["link"])
    cid = out["id"]
    company = company_row(cid)
    day = open_day(company, 2).isoformat()
    slot = tool(admin, cid, "check_availability", day=day, service="check-up")
    assert tool(admin, cid, "book", name="Nadia Farah", phone="0507011011", day=day, time=slot["open_times"][0], service="check-up")["ok"]
    r = owner.get("/api/results?days=7").json()
    assert r["days"] == 7 and r["bookings_by_ai"] >= 1 and r["leads"] >= 5 and r["calls"] == 2 and r["words"]["bookings"] == "Appointments"
    assert r["hours_saved"] > 0
    from app import reports

    html = in_db(lambda db: reports.weekly_html(company, reports.results(db, company, 7)))
    assert "Result Clinic" in html and "Appointments" in html
    assert reports.mail_ready() is False and in_db(reports.send_weekly) == 0


def test_arabic_the_chat_greets_in_arabic_and_the_pages_are_served(admin):
    out = make_company(admin, "Arabic Clinic", "clinic")
    company = company_row(out["id"])
    hello = admin.post(f"/chat/{company.chat_key}/start", json={"lang": "ar"}).json()["greeting"]
    assert "مرحبا" in hello and "Arabic Clinic" in hello
    assert "Hi, I'm" in admin.post(f"/chat/{company.chat_key}/start", json={}).json()["greeting"]
    words = admin.get("/static/i18n.js").text
    assert 'dir = current === "ar" ? "rtl" : "ltr"' in words and "الإعدادات" in words
    assert "data-lang" in admin.get("/widget.js").text or "dataset.lang" in admin.get("/widget.js").text
    for path in ("/", "/demo", "/login", f"/c/{company.slug}", "/static/app.js", "/static/ui.css"):
        assert admin.get(path).status_code == 200, path
    app_js = admin.get("/static/app.js").text
    for page in ("results", "sources", "campaigns", "automation", "plan"):
        assert f"PAGES.{page} = " in app_js
