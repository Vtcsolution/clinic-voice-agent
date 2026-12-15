import hashlib
import hmac
import json
from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

KEY = "key_test_only"
WA_SECRET = "wa_secret_test"
ADMIN = ("boss@platform.test", "admin-pass-123")


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 't.db').as_posix()}")
    monkeypatch.setenv("SECRET_KEY", "secret-for-tests")
    monkeypatch.setenv("ADMIN_EMAIL", ADMIN[0])
    monkeypatch.setenv("ADMIN_PASSWORD", ADMIN[1])
    monkeypatch.setenv("RETELL_API_KEY", KEY)
    monkeypatch.setenv("RETELL_PUBLIC_KEY", "public_key_x")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://crm.test")
    monkeypatch.setenv("WHATSAPP_APP_SECRET", WA_SECRET)
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "verify-me")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("VOICE_FROM_NUMBER", "")
    monkeypatch.setenv("JOBS_ON", "0")
    from app.routes import auth, hooks, public

    for limiter in (auth.tries, public.chat_limit, public.start_limit, public.demo_limit, public.check_limit, hooks.lead_limit):
        limiter.hits.clear()
    return tmp_path


@pytest.fixture()
def admin(env):
    from app.main import app

    with TestClient(app, base_url="https://testserver") as c:
        assert c.post("/auth/login", json={"email": ADMIN[0], "password": ADMIN[1]}).status_code == 200
        yield c


def make_company(admin, name="Marina Homes", niche="real_estate", demo=True, email=""):
    out = admin.post("/admin/companies", json={"name": name, "niche": niche, "demo": demo, "owner_email": email}).json()
    return out


def owner_client(link):
    """A fresh browser that opens the demo link."""
    from app.main import app

    c = TestClient(app, base_url="https://testserver")
    r = c.get(link.replace("https://crm.test", ""), follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/app")
    return c


def company_row(company_id):
    from app.db import session
    from app.models import Company

    with session() as db:
        return db.get(Company, company_id)


def signed(client, path, body, key=KEY):
    from app.retell import sign

    raw = json.dumps(body)
    return client.post(path, content=raw, headers={"X-Retell-Signature": sign(raw, key), "Content-Type": "application/json"})


def tool(client, company_id, tool_name, call_id="call_1", **args):
    call = {"call_id": call_id, "retell_llm_dynamic_variables": {"company_id": str(company_id)}}
    return signed(client, f"/voice/tools/{tool_name}", {"name": tool_name, "args": args, "call": call}).json()


def open_day(company, after=1):
    from app import schedule

    d = schedule.now(company).date() + timedelta(days=after)
    while not schedule.spans(company, d):
        d += timedelta(days=1)
    return d


# ------------------------------------------------------------------ basics

def test_phone_numbers_written_any_way_are_one_person():
    from app.crm import phone_norm

    for raw in ("050 123 4567", "+971 50 123 4567", "00971501234567", "501234567", "971-50-123-4567"):
        assert phone_norm(raw) == "971501234567", raw
    assert phone_norm("+44 7700 900123") == "447700900123"
    assert phone_norm("") == ""


def test_sign_in_wrong_password_and_the_platform_admin(env):
    from app.main import app

    with TestClient(app, base_url="https://testserver") as c:
        assert c.get("/api/overview").status_code == 401
        assert c.post("/auth/login", json={"email": ADMIN[0], "password": "nope"}).status_code == 401
        assert c.post("/auth/login", json={"email": ADMIN[0], "password": ADMIN[1]}).status_code == 200
        me = c.get("/auth/me").json()
        assert me["user"]["role"] == "super" and me["company"] is None
        # a form post from another site (not JSON) is refused
        assert c.post("/admin/companies", data={"name": "x"}).status_code == 415


def test_a_demo_is_made_with_sample_data_and_its_link_signs_the_prospect_in(admin):
    out = make_company(admin, "Palm Realty", "real_estate")
    assert out["link"].startswith("https://crm.test/go/") and out["page"].endswith("/c/palm-realty")
    owner = owner_client(out["link"])
    me = owner.get("/auth/me").json()
    assert me["company"]["name"] == "Palm Realty" and me["company"]["words"]["booking"] == "Viewing" and me["user"]["role"] == "owner"
    o = owner.get("/api/overview").json()
    assert o["stats"]["contacts"] == 5 and o["stats"]["hot"] >= 1
    assert len(owner.get("/api/items").json()["items"]) == 6
    assert owner.get("/api/inbox").json()["conversations"][0]["channel"] == "whatsapp"
    # the prospect cannot reach the platform pages
    assert owner.get("/admin/companies").status_code == 403
    listed = admin.get("/admin/companies").json()["companies"][0]
    assert listed["demo_opened"] == 1 and listed["is_demo"]


def test_one_company_never_sees_another(admin):
    a = owner_client(make_company(admin, "Alpha Clinic", "clinic")["link"])
    b = owner_client(make_company(admin, "Beta Salon", "salon")["link"])
    theirs = b.get("/api/contacts").json()["contacts"][0]["id"]
    assert a.get(f"/api/contacts/{theirs}").status_code == 404
    assert a.patch(f"/api/contacts/{theirs}", json={"name": "Hacked"}).status_code == 404
    assert a.post(f"/api/contacts/{theirs}/notes", json={"text": "x"}).status_code == 404
    assert all(c["name"] != b.get(f"/api/contacts/{theirs}").json()["contact"]["name"] for c in a.get("/api/contacts").json()["contacts"])


# ------------------------------------------------------------------ the call agent's tools

def test_only_the_voice_platform_may_call_the_tools(admin):
    cid = make_company(admin, "Gamma Cars", "cars")["id"]
    body = {"name": "search_items", "args": {"query": "patrol"}, "call": {"call_id": "c1", "retell_llm_dynamic_variables": {"company_id": str(cid)}}}
    assert admin.post("/voice/tools/search_items", json=body).status_code == 401
    assert signed(admin, "/voice/tools/search_items", body, key="another").status_code == 401
    found = signed(admin, "/voice/tools/search_items", body).json()
    assert found["ok"] and "Patrol" in found["results"][0]["title"] and "AED" in found["results"][0]["price"]


def test_booking_by_voice_puts_the_person_in_the_crm_and_the_slot_is_then_gone(admin):
    out = make_company(admin, "Delta Dental", "clinic")
    cid = out["id"]
    company = company_row(cid)
    day = open_day(company, 2).isoformat()
    free = tool(admin, cid, "check_availability", day=day, with_person="Dr Ahmed")
    assert free["ok"], free
    first = free["open_times"][0]
    made = tool(admin, cid, "book", name="Dana Reyes", phone="050 555 0142", day=day, time=first, service="cleaning", with_person="Dr Ahmed")
    assert made["ok"] and "Dr. Ahmed Yousef" in made["say"]
    again = tool(admin, cid, "book", name="Sam Lee", phone="0505550143", day=day, time=first, with_person="Dr Ahmed")
    assert not again["ok"] and "not open" in again["problem"]
    # another doctor is still free at that time
    assert tool(admin, cid, "book", name="Sam Lee", phone="0505550143", day=day, time=first, with_person="Sara")["ok"]
    found = tool(admin, cid, "find_booking", phone="+971505550142")
    assert found["ok"] and found["bookings"][0]["with"].startswith("Dr. Ahmed")
    owner = owner_client(out["link"])
    people = owner.get("/api/contacts?q=Dana").json()["contacts"]
    assert len(people) == 1 and people[0]["stage"] == "booked" and people[0]["lead_status"] == "hot" and people[0]["source"] == "call"


def test_a_long_service_blocks_the_slots_it_covers(admin):
    cid = make_company(admin, "Glow Salon", "salon")["id"]
    company = company_row(cid)
    day = open_day(company, 3).isoformat()
    # full colour = 120 minutes with Maria from 14:00: 15:00 with Maria is taken, 16:00 is free
    assert tool(admin, cid, "book", name="Noor", phone="0501110001", day=day, time="14:00", service="full hair colour", with_person="Maria")["ok"]
    assert not tool(admin, cid, "book", name="Hala", phone="0501110002", day=day, time="15:00", service="haircut", with_person="Maria")["ok"]
    assert tool(admin, cid, "book", name="Hala", phone="0501110002", day=day, time="16:00", service="haircut", with_person="Maria")["ok"]


def test_moving_keeps_the_booking_if_the_new_time_fails_and_cancel_frees_it(admin):
    cid = make_company(admin, "Prime Motors", "cars")["id"]
    company = company_row(cid)
    d1, d2 = open_day(company, 2), open_day(company, 4)
    assert tool(admin, cid, "book", name="Khalid", phone="0509990001", day=d1.isoformat(), time="10:00", service="test drive")["ok"]
    assert not tool(admin, cid, "reschedule_booking", phone="0509990001", new_day=d2.isoformat(), new_time="03:00")["ok"]
    assert tool(admin, cid, "find_booking", phone="0509990001")["bookings"][0]["day"] == d1.isoformat()
    moved = tool(admin, cid, "reschedule_booking", phone="0509990001", new_day=d2.isoformat(), new_time="11:00")
    assert moved["ok"] and moved["say"].startswith("Moved")
    assert len(tool(admin, cid, "find_booking", phone="0509990001")["bookings"]) == 1
    assert tool(admin, cid, "cancel_booking", phone="0509990001")["ok"]
    assert not tool(admin, cid, "find_booking", phone="0509990001")["ok"]


def test_closed_and_past_days_are_refused_in_words(admin):
    cid = make_company(admin, "Sun Clinic", "clinic")["id"]
    company = company_row(cid)
    from app import schedule

    sunday = schedule.now(company).date() + timedelta(days=1)
    while sunday.weekday() != 6:
        sunday += timedelta(days=1)
    assert "closed" in tool(admin, cid, "check_availability", day=sunday.isoformat())["problem"]
    assert "past" in tool(admin, cid, "check_availability", day="2020-01-06")["problem"]
    assert "date" in tool(admin, cid, "check_availability", day="next tuesday")["problem"]
    assert "phone" in tool(admin, cid, "book", name="Dana", phone="", day=open_day(company).isoformat(), time="10:00")["problem"]


def test_a_finished_call_lands_on_the_contact_with_a_follow_up_once(admin):
    out = make_company(admin, "Bay Homes", "real_estate")
    cid = out["id"]
    call = {"call_id": "call_9", "call_type": "phone_call", "direction": "inbound", "from_number": "+971501239999",
            "start_timestamp": 1_800_000_000_000, "retell_llm_dynamic_variables": {"company_id": str(cid)}}
    assert signed(admin, "/voice/webhook", {"event": "call_started", "call": call}).status_code == 204
    call |= {"end_timestamp": 1_800_000_095_000, "transcript": "Agent: Hello\nUser: Hi", "call_analysis": {
        "call_summary": "Wants a 3 bed villa to rent.", "user_sentiment": "Positive",
        "custom_analysis_data": {"lead_status": "follow_up", "customer_name": "Omar Saleh", "reason": "3 bed villa to rent",
                                 "booked": False, "next_step": "Send villa options under 250k."}}}
    for _ in range(2):   # the platform may repeat itself
        signed(admin, "/voice/webhook", {"event": "call_analyzed", "call": call})
    owner = owner_client(out["link"])
    calls = owner.get("/api/calls").json()
    mine = [c for c in calls["calls"] if c["call_id"] == "call_9"][0]
    assert mine["duration_sec"] == 95 and mine["lead_status"] == "follow_up" and mine["contact_id"]
    person = owner.get(f"/api/contacts/{mine['contact_id']}").json()
    assert person["contact"]["name"] == "Omar Saleh" and person["contact"]["phone"] == "+971501239999"
    assert [t["title"] for t in person["tasks"]] == ["Send villa options under 250k."]
    assert any(a["kind"] == "call" for a in person["timeline"])


def test_ai_calls_go_out_only_when_allowed(admin, monkeypatch):
    out = make_company(admin, "Call Homes", "real_estate")
    owner = owner_client(out["link"])
    person = owner.get("/api/contacts").json()["contacts"][0]
    d = owner.get(f"/api/contacts/{person['id']}").json()
    assert not d["can_call"]   # no voice agent set up and no number yet
    assert owner.post(f"/api/contacts/{person['id']}/call", json={"purpose": "Follow up"}).status_code == 409

    from app import voice
    from app.db import session

    with session() as db:
        voice.store(db, voice.agent_key("real_estate"), "agent_re")
    monkeypatch.setenv("VOICE_FROM_NUMBER", "+97140000000")
    sent = {}

    class FakePlatform:
        def __init__(self, key):
            pass

        def phone_call(self, body):
            sent.update(body)
            return {"call_id": "out_1", "from_number": body["from_number"], "to_number": body["to_number"]}

    monkeypatch.setattr(voice, "Platform", FakePlatform)
    monkeypatch.setattr(voice, "CALL_HOURS", (0, 24))
    assert owner.post(f"/api/contacts/{person['id']}/call", json={"purpose": "Follow up on the Marina flat"}).status_code == 200
    assert sent["override_agent_id"] == "agent_re" and sent["metadata"]["company_id"] == str(out["id"])
    v = sent["retell_llm_dynamic_variables"]
    assert v["call_purpose"] == "Follow up on the Marina flat" and v["business_name"] == "Call Homes" and all(isinstance(x, str) for x in v.values())
    monkeypatch.setattr(voice, "CALL_HOURS", (0, 0))
    assert "9 AM to 6 PM" in owner.post(f"/api/contacts/{person['id']}/call", json={"purpose": "Again"}).json()["detail"]


# ------------------------------------------------------------------ the chat agent

class FakeModel:
    """Answers like the chat model: first a tool call, then words."""

    def __init__(self, steps):
        self.steps, self.seen = list(steps), []
        self.messages = self

    def create(self, **kw):
        self.seen.append(kw)
        step = self.steps.pop(0)
        if step[0] == "tool":
            block = SimpleNamespace(type="tool_use", id=f"tu_{len(self.seen)}", name=step[1], input=step[2])
            return SimpleNamespace(content=[block], stop_reason="tool_use")
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=step[1])], stop_reason="end_turn")


def test_the_chat_agent_books_through_its_tools_and_links_the_chat_to_the_contact(admin):
    out = make_company(admin, "Chat Clinic", "clinic")
    cid = out["id"]
    from app import chat
    from app.db import session
    from app.models import Company, Contact

    company = company_row(cid)
    day = open_day(company, 2).isoformat()
    with session() as db:
        c = db.get(Company, cid)
        conv = chat.conversation(db, c, "web", "visitor-" + "x" * 30)
        chat.add(db, conv, "customer", f"Book me a check-up on {day} at 10:00, I'm Lina, 0507770001")
        model = FakeModel([("tool", "book", {"name": "Lina Haddad", "phone": "0507770001", "day": day, "time": "10:00", "service": "dental check-up"}),
                           ("text", "Done, Lina: your check-up is booked.")])
        reply = chat.answer(db, c, conv, client=model)
        assert reply.text == "Done, Lina: your check-up is booked."
        assert conv.contact_id and db.get(Contact, conv.contact_id).name == "Lina Haddad"
        # the tool result went back to the model, and the prompt carries the business facts
        assert model.seen[1]["messages"][-1]["content"][0]["type"] == "tool_result"
        system = model.seen[0]["system"]
        words = "".join(b["text"] for b in system)
        assert "Chat Clinic" in words and "Daman" in words
        # the business part is kept ready by the model (cheaper); the clock is in the part read fresh
        assert system[0]["cache_control"] == {"type": "ephemeral"} and "It is now" not in system[0]["text"] and "It is now" in system[1]["text"]
        # a second answer for the same message is never made
        assert chat.answer(db, c, conv, client=FakeModel([("text", "again")])) is None


def test_website_chat_without_a_model_key_says_the_team_will_reply_and_a_person_can_answer(admin):
    out = make_company(admin, "Web Salon", "salon")
    company = company_row(out["id"])
    start = admin.post(f"/chat/{company.chat_key}/start", json={}).json()
    assert len(start["visitor"]) >= 30 and "Web Salon" in start["greeting"]
    sent = admin.post(f"/chat/{company.chat_key}/send", json={"visitor": start["visitor"], "text": "Price of a facial?"})
    assert sent.headers["access-control-allow-origin"] == "*"
    texts = [m["text"] for m in sent.json()["messages"]]
    assert texts[0] == "Price of a facial?" and "team will reply" in texts[1]
    owner = owner_client(out["link"])
    conv = [c for c in owner.get("/api/inbox").json()["conversations"] if c["channel"] == "web"][0]
    assert conv["unread"] == 1
    assert owner.post(f"/api/inbox/{conv['id']}/send", json={"text": "A facial is AED 300."}).status_code == 200
    assert owner.get(f"/api/inbox/{conv['id']}").json()["conversation"]["ai_on"] is False
    polled = admin.get(f"/chat/{company.chat_key}/messages?visitor={start['visitor']}&after=0").json()["messages"]
    assert polled[-1]["text"] == "A facial is AED 300."
    # someone without the visitor id reads nothing
    assert admin.get(f"/chat/{company.chat_key}/messages?visitor={'y' * 40}&after=0").json()["messages"] == []


# ------------------------------------------------------------------ WhatsApp

def wa_body(pid, sender, text, msg_id="wamid.1", name="Reem"):
    return {"entry": [{"changes": [{"value": {"metadata": {"phone_number_id": pid}, "contacts": [{"wa_id": sender, "profile": {"name": name}}],
                                              "messages": [{"from": sender, "id": msg_id, "type": "text", "text": {"body": text}}]}}]}]}


def wa_post(client, body, secret=WA_SECRET):
    raw = json.dumps(body).encode()
    sig = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return client.post("/whatsapp/webhook", content=raw, headers={"X-Hub-Signature-256": sig, "Content-Type": "application/json"})


def test_whatsapp_messages_make_a_contact_get_an_answer_and_are_kept_once(admin, monkeypatch):
    out = make_company(admin, "WA Homes", "real_estate")
    owner = owner_client(out["link"])
    assert owner.put("/api/settings/whatsapp", json={"phone_number_id": "1234567", "token": "EAAG-token", "template": "booking_reminder"}).status_code == 200
    assert admin.get("/whatsapp/webhook?hub.mode=subscribe&hub.verify_token=verify-me&hub.challenge=42").text == "42"
    assert admin.get("/whatsapp/webhook?hub.mode=subscribe&hub.verify_token=wrong&hub.challenge=42").status_code == 403

    from app import whatsapp
    from app.security import decrypt

    sent = []
    monkeypatch.setattr(whatsapp, "_post", lambda company, body: (sent.append((decrypt(company.wa_token), body)) or (True, "wamid.out")))
    body = wa_body("1234567", "971555000111", "Do you have 1 bed in JVC?")
    assert wa_post(admin, body, secret="wrong").status_code == 401
    assert wa_post(admin, body).status_code == 200
    assert wa_post(admin, body).status_code == 200   # Meta sends it again: kept once
    assert len(sent) == 1 and sent[0][0] == "EAAG-token" and sent[0][1]["to"] == "971555000111"
    inbox = owner.get("/api/inbox").json()["conversations"]
    wa = [c for c in inbox if c["name"] == "Reem"][0]
    msgs = owner.get(f"/api/inbox/{wa['id']}").json()["messages"]
    assert [m["role"] for m in msgs] == ["customer", "ai"] and msgs[1]["status"] == "sent"
    person = owner.get(f"/api/contacts?q=Reem").json()["contacts"][0]
    assert person["phone"] == "+971555000111" and person["source"] == "whatsapp"
    # the token is never shown back
    assert "EAAG" not in json.dumps(owner.get("/api/settings").json())


def test_reminders_go_out_on_whatsapp_once_for_real_companies(admin, monkeypatch):
    out = make_company(admin, "Remind Clinic", "clinic", demo=False, email="owner@remind.test")
    owner = owner_client(out["link"])
    owner.put("/api/settings/whatsapp", json={"phone_number_id": "999", "token": "tok", "template": "booking_reminder"})
    from app import jobs, schedule, whatsapp

    company = company_row(out["id"])
    soon = schedule.now(company) + timedelta(hours=3)
    day = soon.date()
    spans = schedule.spans(company, day)
    if not spans:
        pytest.skip("closed tomorrow at this hour")
    from app.db import session
    from app.models import Company

    sent = []
    monkeypatch.setattr(whatsapp, "send_template", lambda c, to, name, lang, params: (sent.append((to, name, params)) or (True, "id")))
    with session() as db:
        c = db.get(Company, out["id"])
        c.hours = {str(day.weekday()): [["00:00", "23:59"]]}
        c.slot_minutes = 30
        t = f"{soon.hour:02d}:{0 if soon.minute < 30 else 30:02d}"
        made = schedule.book(db, c, name="Mona Ali", phone="0501231234", day=day.isoformat(), time_text=t, what="check-up")
        assert made["ok"], made
    assert jobs.send_reminders() == 1
    assert jobs.send_reminders() == 0
    assert sent[0][0] == "971501231234" and sent[0][1] == "booking_reminder" and sent[0][2][0] == "Mona"


# ------------------------------------------------------------------ the team and settings

def test_owner_invites_staff_and_staff_cannot_change_settings(admin):
    out = make_company(admin, "Team Cars", "cars")
    owner = owner_client(out["link"])
    link = owner.post("/api/team", json={"email": "ali@teamcars.test", "name": "Ali"}).json()["link"]
    staff = owner_client(link)
    assert staff.get("/auth/me").json()["user"]["role"] == "staff"
    assert staff.get("/api/contacts").status_code == 200
    s = owner.get("/api/settings").json()["business"]
    assert staff.put("/api/settings", json={**s, "name": "Mine now"}).status_code == 403
    assert staff.post("/api/auth/password", json={"new": "x"}).status_code in (404, 405)
    assert staff.post("/auth/password", json={"new": "a-good-password"}).status_code == 200
    from app.main import app

    with TestClient(app, base_url="https://testserver") as fresh:
        assert fresh.post("/auth/login", json={"email": "ali@teamcars.test", "password": "a-good-password"}).status_code == 200


def test_settings_hours_and_people_reach_the_agents(admin):
    out = make_company(admin, "Hours Salon", "salon")
    owner = owner_client(out["link"])
    s = owner.get("/api/settings").json()["business"]
    s |= {"hours": {"0": [["10:00", "14:00"]], "5": [["bad", "x"]]}, "resources": ["Amira", " "], "knowledge": "Parking: free at the back."}
    assert owner.put("/api/settings", json=s).status_code == 200
    from app import prompts

    company = company_row(out["id"])
    assert company.hours == {"0": [["10:00", "14:00"]]} and company.resources == ["Amira"]
    facts = prompts.facts(company)
    assert "Monday 10 AM to 2 PM" in facts and "Amira" in facts and "Parking: free at the back." in facts


def test_contacts_import_export_and_pipeline_moves(admin):
    out = make_company(admin, "Import Homes", "real_estate")
    owner = owner_client(out["link"])
    r = owner.post("/api/contacts/import", json={"csv": "name,phone,area\nZed,0501112222,JVC\nAhmed Al Mansoori,+971501234501,\n,,\n"}).json()
    assert (r["added"], r["updated"], r["skipped"]) == (1, 1, 1)
    zed = owner.get("/api/contacts?q=Zed").json()["contacts"][0]
    assert zed["details"] == {"area": "JVC"}
    assert owner.patch(f"/api/contacts/{zed['id']}", json={"stage": "viewing"}).status_code == 200
    lanes = {l["key"]: l for l in owner.get("/api/pipeline").json()["stages"]}
    assert any(c["id"] == zed["id"] for c in lanes["viewing"]["contacts"])
    assert "Zed" in owner.get("/api/contacts.csv").text
    assert owner.post("/api/contacts", json={"name": "Twin", "phone": "050 111 2222"}).status_code == 409
