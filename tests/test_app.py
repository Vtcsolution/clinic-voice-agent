import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

KEY = "key_test_only"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("RETELL_API_KEY", KEY)
    monkeypatch.setenv("RETELL_PUBLIC_KEY", "public_key_x")
    monkeypatch.setenv("RETELL_AGENT_ID", "agent_x")
    monkeypatch.setenv("DASHBOARD_PASSWORD", "open-sesame")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://voice.test")
    from app.main import app

    return TestClient(app)


def signed(client, path, body, key=KEY):
    from app.retell import sign

    raw = json.dumps(body)
    return client.post(path, content=raw, headers={"X-Retell-Signature": sign(raw, key), "Content-Type": "application/json"})


def tool(client, name, **args):
    return signed(client, f"/tools/{name}", {"name": name, "args": args, "call": {"call_id": "call_1"}}).json()


def open_day(after=1):
    """The next day the clinic is open, at least `after` days from now."""
    from app import booking

    d = booking.now().date() + timedelta(days=after)
    while d.weekday() not in booking.HOURS:
        d += timedelta(days=1)
    return d


def test_only_the_platform_may_call_the_tools_and_the_webhook(client):
    body = {"name": "check_availability", "args": {"day": open_day().isoformat()}}
    assert client.post("/tools/check_availability", json=body).status_code == 401
    assert signed(client, "/tools/check_availability", body, key="another_key").status_code == 401
    assert client.post("/webhooks/retell", json={"event": "call_started", "call": {"call_id": "c"}}).status_code == 401
    # a signature older than five minutes is refused, even with the right key
    from app.retell import sign

    raw = json.dumps(body)
    old = sign(raw, KEY, at_ms=1_000_000)
    assert client.post("/tools/check_availability", content=raw, headers={"X-Retell-Signature": old}).status_code == 401
    assert signed(client, "/tools/check_availability", body).status_code == 200


def test_a_caller_books_and_the_slot_is_then_gone(client):
    day = open_day().isoformat()
    free = tool(client, "check_availability", day=day)
    assert free["ok"] and 1 <= len(free["open_times"]) <= 4
    first = free["open_times"][0]

    made = tool(client, "book_appointment", patient_name="Dana Reyes", phone="+1 (555) 010-0142", day=day, time=first, reason="cleaning", new_patient=True)
    assert made["ok"] and "Dana Reyes" in made["say"]

    # the same slot can't be booked twice, and the agent gets other times to offer
    twice = tool(client, "book_appointment", patient_name="Sam Lee", phone="5550100143", day=day, time=first)
    assert not twice["ok"] and "not open" in twice["problem"] and first not in twice["open_times"]

    # found by the phone number, however it is written
    found = tool(client, "find_appointment", phone="555-010-0142")
    assert found["ok"] and found["appointments"][0]["patient_name"] == "Dana Reyes"


def test_closed_days_past_days_and_missing_details_are_refused_in_words(client):
    from app import booking

    sunday = booking.now().date() + timedelta(days=1)
    while sunday.weekday() != 6:
        sunday += timedelta(days=1)
    assert "closed" in tool(client, "check_availability", day=sunday.isoformat())["problem"]
    assert "past" in tool(client, "check_availability", day="2020-01-06")["problem"]
    assert "date" in tool(client, "check_availability", day="next tuesday")["problem"]
    day = open_day().isoformat()
    assert "name" in tool(client, "book_appointment", patient_name="", phone="5550100142", day=day, time="09:00")["problem"]
    assert "phone" in tool(client, "book_appointment", patient_name="Dana Reyes", phone="", day=day, time="09:00")["problem"]
    # 12:30 is the lunch hour on a weekday: never a slot
    weekday = open_day()
    while weekday.weekday() > 3:
        weekday += timedelta(days=1)
    assert not tool(client, "book_appointment", patient_name="Dana Reyes", phone="5550100142", day=weekday.isoformat(), time="12:30")["ok"]


def test_moving_keeps_the_visit_if_the_new_time_fails_and_cancel_frees_the_slot(client):
    day, other = open_day(1), open_day(3)
    tool(client, "book_appointment", patient_name="Dana Reyes", phone="5550100142", day=day.isoformat(), time="09:00")

    bad = tool(client, "reschedule_appointment", phone="5550100142", new_day=other.isoformat(), new_time="03:00")
    assert not bad["ok"]
    assert tool(client, "find_appointment", phone="5550100142")["appointments"][0]["day"] == day.isoformat()

    moved = tool(client, "reschedule_appointment", phone="5550100142", new_day=other.isoformat(), new_time="10:00 AM")
    assert moved["ok"] and moved["say"].startswith("Moved")
    kept = tool(client, "find_appointment", phone="5550100142")["appointments"]
    assert len(kept) == 1 and kept[0]["day"] == other.isoformat()

    assert tool(client, "cancel_appointment", phone="5550100142")["ok"]
    assert not tool(client, "find_appointment", phone="5550100142")["ok"]
    assert tool(client, "book_appointment", patient_name="Sam Lee", phone="5550100143", day=other.isoformat(), time="10:00")["ok"]


def test_a_finished_call_shows_on_the_dashboard_with_its_lead_mark(client):
    call = {"call_id": "call_9", "call_type": "web_call", "start_timestamp": 1_800_000_000_000}
    assert signed(client, "/webhooks/retell", {"event": "call_started", "call": call}).status_code == 204
    call |= {"end_timestamp": 1_800_000_095_000, "disconnection_reason": "agent_hangup", "transcript": "Agent: Hello\nUser: Hi"}
    signed(client, "/webhooks/retell", {"event": "call_ended", "call": call})
    call |= {"call_analysis": {"call_summary": "Booked a cleaning.", "user_sentiment": "Positive", "custom_analysis_data": {
        "lead_status": "hot", "caller_name": "Dana Reyes", "call_reason": "cleaning", "appointment_booked": True, "follow_up_note": "Confirm insurance."}}}
    signed(client, "/webhooks/retell", {"event": "call_analyzed", "call": call})

    assert client.get("/api/dashboard").status_code == 401
    assert client.get("/api/dashboard", auth=("clinic", "wrong")).status_code == 401
    data = client.get("/api/dashboard", auth=("clinic", "open-sesame")).json()
    assert data["stats"] == {"calls": 1, "booked": 1, "hot": 1, "follow_up": 0, "cold": 0}
    row = data["calls"][0]
    assert row["lead_status"] == "hot" and row["duration_sec"] == 95 and row["summary"] == "Booked a cleaning." and row["transcript"].startswith("Agent")


def test_the_dashboard_is_closed_when_no_password_is_set(client, monkeypatch):
    monkeypatch.setenv("DASHBOARD_PASSWORD", "")
    assert client.get("/api/dashboard", auth=("clinic", "")).status_code == 401


def test_the_page_gets_only_browser_safe_settings(client):
    cfg = client.get("/api/config").json()
    assert cfg["ready"] and cfg["public_key"] == "public_key_x" and cfg["agent_id"] == "agent_x"
    assert KEY not in json.dumps(cfg)
    assert client.get("/").status_code == 200 and client.get("/static/call.js").status_code == 200


def test_what_is_sent_to_the_platform_is_complete(client):
    from app.config import settings
    from app.setup_agent import agent_body, llm_body, pick_voice

    s = settings()
    llm = llm_body(s)
    assert "{{current_time}}" in llm["general_prompt"] and "911" in llm["general_prompt"] and s.clinic_name in llm["begin_message"]
    names = [t["name"] for t in llm["general_tools"]]
    assert names == ["end_call", "check_availability", "book_appointment", "find_appointment", "cancel_appointment", "reschedule_appointment"]
    from app.main import TOOLS

    for t in llm["general_tools"][1:]:
        assert t["url"] == f"https://voice.test/tools/{t['name']}" and t["name"] in TOOLS and t["parameters"]["type"] == "object"
    agent = agent_body(s, "llm_1", "voice_1")
    assert agent["webhook_url"] == "https://voice.test/webhooks/retell" and agent["response_engine"] == {"type": "retell-llm", "llm_id": "llm_1"}
    assert {d["name"] for d in agent["post_call_analysis_data"]} >= {"lead_status", "follow_up_note"}
    voices = [{"voice_id": "a", "gender": "male", "accent": "American", "provider": "retell"}, {"voice_id": "b", "gender": "female", "accent": "American", "provider": "elevenlabs"}]
    assert pick_voice(voices) == "b"
