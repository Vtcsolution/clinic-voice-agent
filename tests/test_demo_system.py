"""One demo system: a prompt about the business, only the parts the prospect asked for, agents that sound like a person."""

from tests.test_app import admin, env, make_company, owner_client  # noqa: F401


def test_a_demo_is_trained_with_one_prompt_and_shows_only_what_was_asked(admin):
    r = admin.post("/admin/companies", json={"name": "Blue Sea Yachts", "niche": "cars", "demo": True,
                                             "brief": "We rent yachts. Never confirm a booking; the team checks first.", "panels": ["calls", "nonsense"]})
    assert r.status_code == 200
    made = r.json()
    row = next(c for c in admin.get("/admin/companies").json()["companies"] if c["id"] == made["id"])
    assert row["panels"] == ["calls"] and "Never confirm" in row["brief"]
    assert [p["key"] for p in admin.get("/admin/companies").json()["panels"]] == ["calls", "chat", "crm", "bookings", "grow", "social"]

    # the prospect's menu: the call page stays, the rest of the product is gone
    owner = owner_client(made["link"])
    hidden = owner.get("/auth/me").json()["company"]["hidden_pages"]
    assert "calls" not in hidden and {"inbox", "pipeline", "calendar", "campaigns"} <= set(hidden)
    page = owner.get(f"/api/public/business/{row['slug']}").json()
    assert page["show_call"] is True and page["show_chat"] is False

    # both agents follow the prompt
    from app import prompts
    from app.db import session
    from app.models import Company

    with session() as db:
        c = db.get(Company, made["id"])
        assert "Never confirm a booking" in prompts.chat_prompt(c, "web", "Monday")
        assert "Never confirm a booking" in prompts.voice_variables(c)["brief"]

    # changed later in one step; everything ticked means everything shown
    r = admin.put(f"/admin/companies/{made['id']}/train", json={"brief": "Now we also sell boats.", "agent_name": "Maya",
                                                                "panels": ["calls", "chat", "crm", "bookings", "grow", "social"]})
    assert r.status_code == 200 and r.json()["panels"] == []
    me = owner.get("/auth/me").json()["company"]
    assert me["hidden_pages"] == [] and me["agent_name"] == "Maya"
    assert admin.put("/admin/companies/999999/train", json={}).status_code == 404
    assert owner.put(f"/admin/companies/{made['id']}/train", json={"brief": "x"}).status_code in (401, 403)


def test_a_business_without_a_prompt_or_panels_sees_everything(admin):
    made = make_company(admin)
    owner = owner_client(made["link"])
    assert owner.get("/auth/me").json()["company"]["hidden_pages"] == []

    from app import prompts
    from app.db import session
    from app.models import Company

    with session() as db:
        c = db.get(Company, made["id"])
        assert prompts.voice_variables(c)["brief"] == "None."


def test_the_agents_sound_like_a_person_and_stay_honest_when_asked():
    from app import prompts
    from app.niches import NICHES

    for n in NICHES.values():
        words = prompts.voice_prompt(n)
        assert "Do not introduce yourself as an AI" in words
        assert "say honestly" in words                      # a sincere "are you a real person?" gets a true answer
        assert "{{brief}}" in words and "the AI assistant of {{business_name}}, a" not in words


def test_the_chat_runs_on_the_small_model_unless_told_otherwise(env, monkeypatch):
    from app.config import settings

    monkeypatch.delenv("CHAT_MODEL", raising=False)
    assert settings().chat_model == "claude-haiku-5-5"


def test_a_demo_gets_a_short_test_then_points_to_greatodeal_support(admin):
    from sqlalchemy import select

    from app import chat, plans, voice
    from app.db import session
    from app.models import Call, Company, Message

    make_company(admin, "Limit Dental", "clinic")
    with session() as db:
        c = db.scalar(select(Company).where(Company.slug == "limit-dental"))
        assert c.is_demo and plans.seconds_left(db, c) == plans.PLANS["demo"]["call_minutes"] * 60
        # our own team's test call is not counted
        voice.record(db, c, "call_ended", {"call_id": "team1", "call_type": "web_call", "metadata": {"look": "1"}, "start_timestamp": 0, "end_timestamp": 240_000})
        db.flush()
        assert plans.seconds_left(db, c) == 300
        # the prospect talks for 5 minutes: the test is used up, the page says who to contact, the team still can call
        voice.record(db, c, "call_ended", {"call_id": "them1", "call_type": "web_call", "metadata": {}, "start_timestamp": 0, "end_timestamp": 300_000})
        db.flush()
        assert plans.seconds_left(db, c) == 0 and not plans.calls_ok(db, c)
        cfg = voice.web_call_config(db, c)
        assert cfg["ready"] is False and "support team" in cfg["limit_note"] and "wa.me/923011060841" in cfg["limit_note"]
        assert voice.web_call_config(db, c, team=True)["limit_note"] == ""
        # the chat: past its replies, it answers once with the support note, then stays quiet
        conv = chat.conversation(db, c, "web", "visitor-1")
        for i in range(plans.PLANS["demo"]["ai_replies"]):
            chat.add(db, conv, "ai", f"answer {i}")
        chat.add(db, conv, "customer", "One more question")
        first = chat.answer(db, c, conv)
        assert first is not None and first.text == plans.limit_note()
        chat.add(db, conv, "customer", "Hello?")
        assert chat.answer(db, c, conv) is None
        assert db.scalar(select(Call).where(Call.call_id == "team1")).purpose == plans.TEAM_TEST
        assert db.query(Message).filter(Message.text == plans.limit_note()).count() == 1
