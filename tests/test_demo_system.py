"""One demo system: a prompt about the business, only the parts the prospect asked for, agents that sound like a person."""

from tests.test_app import admin, env, make_company, owner_client  # noqa: F401


def test_a_demo_is_trained_with_one_prompt_and_shows_only_what_was_asked(admin):
    r = admin.post("/admin/companies", json={"name": "Blue Sea Yachts", "niche": "cars", "demo": True,
                                             "brief": "We rent yachts. Never confirm a booking; the team checks first.", "panels": ["calls", "nonsense"]})
    assert r.status_code == 200
    made = r.json()
    row = next(c for c in admin.get("/admin/companies").json()["companies"] if c["id"] == made["id"])
    assert row["panels"] == ["calls"] and "Never confirm" in row["brief"]
    assert [p["key"] for p in admin.get("/admin/companies").json()["panels"]] == ["calls", "chat", "crm", "bookings", "grow"]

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
                                                                "panels": ["calls", "chat", "crm", "bookings", "grow"]})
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
