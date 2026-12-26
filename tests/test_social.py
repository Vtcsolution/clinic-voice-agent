"""Social media posting: write or let the AI write, post now or later on each connected platform,
retry what failed, tell the bell, and the autopilot keeps next week full."""

import base64
from datetime import datetime, timedelta, timezone

from tests.test_app import admin, env, make_company, owner_client  # noqa: F401
from tests.test_clients import _company

JPG = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0" + b"0" * 200).decode()
PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 200).decode()


def test_a_demo_shows_a_week_of_posts_and_posts_without_sending_anything(admin, monkeypatch):
    from app import social

    sent = []
    monkeypatch.setattr(social, "SENDERS", {k: (lambda *a, **kw: sent.append(a) or ("x", "")) for k in social.PLATFORMS})
    made = make_company(admin, name="Demo Smiles", niche="clinic")
    owner = owner_client(made["link"])
    d = owner.get("/api/social").json()
    assert d["demo"] and {p["status"] for p in d["posts"]} == {"posted", "scheduled", "draft"}
    assert d["month"]["posted"] == 2 and d["month"]["likes"] > 0 and all(p["ready"] for p in d["platforms"])

    # a picture: kept here and served by a public link for Instagram and Facebook
    pic = owner.post("/api/social/media", json={"data": JPG, "name": "smile.jpg"}).json()["media"]
    served = owner.get(pic["url"].replace("https://crm.test", ""))
    assert served.status_code == 200 and served.headers["content-type"] == "image/jpeg"
    assert owner.post("/api/social/media", json={"data": "data:image/jpeg;base64," + base64.b64encode(b"not a jpg").decode()}).status_code == 422

    out = owner.post("/api/social/posts", json={"text": "Open on Saturday.", "platforms": ["facebook", "instagram", "x"], "media_id": pic["id"], "when": "now"}).json()
    assert out["post"]["status"] == "posted" and all(r["demo"] for r in out["post"]["results"].values()) and not sent
    assert owner.request("DELETE", f"/api/social/media/{pic['id']}", json={}).status_code == 200   # the post already went out

    # the AI writer in a demo gives sample drafts on the next good days
    w = owner.post("/api/social/write", json={"topic": "teeth whitening", "count": 2, "platforms": ["linkedin"]}).json()
    assert len(w["posts"]) == 2 and all(p["status"] == "draft" and p["post_at"] for p in w["posts"])
    ok = owner.post(f"/api/social/posts/{w['posts'][0]['id']}/approve", json={}).json()
    assert ok["post"]["status"] == "scheduled"


def test_a_real_business_posts_only_where_it_is_connected_and_failures_are_retried_then_told(admin, monkeypatch):
    from app import integrations, social
    from app.db import session
    from app.models import Activity, Company, SocialPost

    made = make_company(admin, name="Cedar Cafe", niche="salon", demo=False, email="boss@cedar.example")
    owner = owner_client(made["link"])
    r = owner.post("/api/social/posts", json={"text": "Hello", "platforms": ["telegram"], "when": "now"})
    assert r.status_code == 409 and "Connect Telegram" in r.json()["detail"]

    # connect Telegram: tested first, saved only when the bot is an admin of the channel
    monkeypatch.setattr(social, "test_telegram", lambda token, chat: {"ok": token == "good", "why": "Connected: Cedar news." if token == "good" else "refused",
                                                                      "chat": "-100123", "username": "cedarnews", "title": "Cedar news"})
    assert owner.put("/api/integrations/telegram", json={"tg_token": "bad", "chat": "@cedarnews"}).status_code == 422
    items = {i["key"]: i for i in owner.put("/api/integrations/telegram", json={"tg_token": "good", "chat": "@cedarnews"}).json()["items"]}
    assert items["telegram"]["on"] and items["telegram"]["values"]["has_tg"] and "good" not in str(items["telegram"]["values"])
    c = _company(made["id"])
    assert social.connected(c)["telegram"] and social.accounts(c)["telegram"]["chat"] == "-100123"

    # schedule at a time in the business's own clock
    at = (datetime.now(timezone.utc) + timedelta(days=2)).astimezone(social.schedule.now(c).tzinfo).strftime("%Y-%m-%dT%H:%M")
    p = owner.post("/api/social/posts", json={"text": "Fresh bread every morning.", "platforms": ["telegram"], "when": "at", "at": at}).json()["post"]
    assert p["status"] == "scheduled" and p["post_at"]

    # the network fails twice, then works: tried again, then posted, and the bell hears it
    tries = []

    def flaky(company, post, media):  # noqa: ANN001
        tries.append(post.id)
        if len(tries) < 3:
            raise RuntimeError("timeout")
        return "77", "https://t.me/cedarnews/77"

    monkeypatch.setattr(social, "SENDERS", {**social.SENDERS, "telegram": flaky})
    later = datetime.now(timezone.utc) + timedelta(days=3)
    for step in range(3):
        with session() as db:
            social.publish_due(db, later + timedelta(hours=step))
    with session() as db:
        row = db.get(SocialPost, p["id"])
        assert row.status == "posted" and row.results["telegram"]["url"].endswith("/77") and row.tries == 3
        assert any("Posted on Telegram" in a.text for a in db.query(Activity).filter_by(company_id=made["id"], kind="social"))
    assert any(n["kind"] == "social" for n in owner.get("/api/notices").json()["items"])

    # a refusal is not retried: it fails at once with the reason
    def refused(company, post, media):  # noqa: ANN001
        raise social.Refused("Telegram said: bot was kicked")

    monkeypatch.setattr(social, "SENDERS", {**social.SENDERS, "telegram": refused})
    p2 = owner.post("/api/social/posts", json={"text": "Closed today.", "platforms": ["telegram"], "when": "now"}).json()["post"]
    assert p2["status"] == "failed" and "kicked" in p2["results"]["telegram"]["why"]

    # Instagram needs a JPG; X needs 280 letters or fewer: checked before anything is sent
    with session() as db:
        post = SocialPost(company_id=made["id"], text="x" * 300, platforms=["x"])
        assert "Too long for X" in social.check("x", post, None)
        assert social.check("instagram", post, None) == "Instagram needs a picture."
        png = social.save_media(db, db.get(Company, made["id"]), PNG)
        assert social.check("instagram", post, png) == "Instagram only takes JPG pictures."
        assert social.x_length("Look https://example.com/a/very/long/link/that/goes/on/and/on") == 5 + 23


def test_the_autopilot_fills_next_week_once_a_day_and_waits_for_the_ok(admin, monkeypatch):
    from app import social
    from app.db import session
    from app.models import Company, SocialPost

    made = make_company(admin, name="Pine Gym", niche="salon", demo=False, email="boss@pine.example")
    owner = owner_client(made["link"])
    monkeypatch.setattr(social, "test_telegram", lambda token, chat: {"ok": True, "why": "ok", "chat": "-1", "username": "pine", "title": "Pine"})
    owner.put("/api/integrations/telegram", json={"tg_token": "t", "chat": "@pine"})
    r = owner.put("/api/social/auto", json={"on": True, "per_week": 3, "days": [0, 1, 2, 3, 4, 5, 6], "time": "09:30", "platforms": ["telegram", "x"], "approve": True})
    assert r.status_code == 409          # X is not connected
    cfg = owner.put("/api/social/auto", json={"on": True, "per_week": 3, "days": [0, 1, 2, 3, 4, 5, 6], "time": "09:30", "platforms": ["telegram"], "approve": True}).json()["auto"]
    assert cfg["time"] == "09:30" and cfg["platforms"] == ["telegram"]

    asked = []

    def writer(c, topic, count, plats, emoji, db):  # noqa: ANN001
        asked.append(count)
        return [f"Post {i}" for i in range(count)]

    noon = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)
    with session() as db:
        assert social.run_autopilot(db, noon, writer) == 3
    with session() as db:
        assert social.run_autopilot(db, noon + timedelta(hours=1), writer) == 0   # once a day
        rows = list(db.query(SocialPost).filter_by(company_id=made["id"]))
        assert len(rows) == 3 and all(p.status == "draft" and p.made_by == "ai" for p in rows)
        assert len({social.aware(p.post_at).date() for p in rows}) == 3            # one a day
        c = db.get(Company, made["id"])
        c.social = {**c.social, "auto_day": ""}
    with session() as db:
        assert social.run_autopilot(db, noon + timedelta(hours=2), writer) == 0   # the week is already full
    assert asked == [3]


def test_x_requests_are_signed_and_the_ai_answer_is_read_safely():
    from app import social

    k = {"x_key": "ck", "x_secret": "cs", "x_token": "at", "x_token_secret": "ats"}
    head = social.oauth1_header("POST", "https://api.x.com/2/tweets", k)
    assert head.startswith("OAuth ") and 'oauth_consumer_key="ck"' in head and "oauth_signature=" in head and 'oauth_token="at"' in head
    assert social.parse_posts('Here: {"posts": ["One post", "Two post"]}') == ["One post", "Two post"]
    assert social.parse_posts("First post text here, long enough.\n\nSecond post text here, long enough.") == [
        "First post text here, long enough.", "Second post text here, long enough."]


def test_the_easiest_start_one_click_turns_on_social_posts_and_writes_the_first_week(admin, monkeypatch):
    from app import social

    made = make_company(admin, name="Easy Bakery", niche="salon", demo=False, email="boss@easy.example")
    owner = owner_client(made["link"])
    steps = {s["key"]: s for s in owner.get("/api/overview").json()["setup"]}
    assert list(steps) == ["learn", "talk", "site", "channels", "social", "team"] and not steps["social"]["ready"]
    assert owner.post("/api/social/quick", json={}).status_code == 409          # nothing connected yet

    monkeypatch.setattr(social, "test_telegram", lambda token, chat: {"ok": True, "why": "ok", "chat": "-1", "username": "easy", "title": "Easy"})
    owner.put("/api/integrations/telegram", json={"tg_token": "t", "chat": "@easy"})
    monkeypatch.setattr(social, "write", lambda c, topic, count, plats, emoji, db: [f"Fresh post {i}" for i in range(count)])
    out = owner.post("/api/social/quick", json={}).json()
    assert out["auto"]["on"] and out["auto"]["approve"] and out["auto"]["platforms"] == ["telegram"] and out["made"] == 3
    posts = owner.get("/api/social").json()["posts"]
    assert len(posts) == 3 and all(p["status"] == "draft" for p in posts)
    steps = {s["key"]: s for s in owner.get("/api/overview").json()["setup"]}
    assert steps["social"]["done"]
    assert owner.post("/api/social/quick", json={}).json()["made"] == 0           # clicked twice: nothing doubles
