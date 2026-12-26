"""Easy to operate: keys typed in the panel, the Start here steps, the setup steps of a business."""

import json

from tests.test_app import admin, env, make_company, owner_client  # noqa: F401


def test_keys_typed_in_the_panel_work_at_once_and_stay_secret(admin):
    from app.config import settings

    chat = next(c for c in admin.get("/admin/platform").json()["connections"] if c["key"] == "chat")
    assert chat["on"] is False and settings().anthropic_api_key == ""

    r = admin.put("/admin/connections/chat", json={"values": {"ANTHROPIC_API_KEY": "sk-typed-in-panel"}})
    assert r.status_code == 200 and r.json()["on"] is True
    assert settings().anthropic_api_key == "sk-typed-in-panel"          # works without a restart
    page = admin.get("/admin/platform").json()
    assert "sk-typed-in-panel" not in json.dumps(page)                  # never sent back
    assert next(c for c in page["connections"] if c["key"] == "chat")["typed_here"] is True

    # kept encrypted, and loaded again on the next start
    from app import config, keys
    from app.db import session
    from app.models import Setting

    with session() as db:
        assert "sk-typed-in-panel" not in db.get(Setting, "env:ANTHROPIC_API_KEY").value
        config.OVERRIDES.clear()
        keys.load(db)
    assert settings().anthropic_api_key == "sk-typed-in-panel"

    # an empty field keeps what was saved; a plain value is shown back, a password is not
    admin.put("/admin/connections/email", json={"values": {"SMTP_HOST": "smtp.mail.test", "SMTP_USER": "me@mail.test", "SMTP_PASSWORD": "mail-pass"}})
    admin.put("/admin/connections/email", json={"values": {"SMTP_HOST": "smtp2.mail.test", "SMTP_PASSWORD": ""}})
    s = settings()
    assert (s.smtp_host, s.smtp_password, s.smtp_from) == ("smtp2.mail.test", "mail-pass", "me@mail.test")
    email = next(c for c in admin.get("/admin/platform").json()["connections"] if c["key"] == "email")
    shown = {f["name"]: f["value"] for f in email["fields"]}
    assert email["on"] and shown["SMTP_HOST"] == "smtp2.mail.test" and shown["SMTP_PASSWORD"] == ""
    assert admin.put("/admin/connections/email", json={"values": {"SMTP_PORT": "abc"}}).status_code == 422

    # removing goes back to what the server file says
    assert admin.request("DELETE", "/admin/connections/chat", json={}).status_code == 200
    assert settings().anthropic_api_key == ""
    assert admin.put("/admin/connections/nothing", json={"values": {}}).status_code == 404


def test_only_the_platform_admin_can_type_keys(admin):
    owner = owner_client(make_company(admin)["link"])
    assert owner.put("/admin/connections/chat", json={"values": {"ANTHROPIC_API_KEY": "x"}}).status_code in (401, 403)
    assert owner.get("/admin/start").status_code in (401, 403)


def test_start_here_steps_follow_what_is_done(admin):
    steps = {s["key"]: s["done"] for s in admin.get("/admin/start").json()["steps"]}
    assert steps["voice"] is True and steps["chat"] is False and steps["demo"] is False and steps["find"] is False
    make_company(admin, niche="clinic")
    admin.put("/admin/connections/chat", json={"values": {"ANTHROPIC_API_KEY": "sk-x"}})
    steps = {s["key"]: s["done"] for s in admin.get("/admin/start").json()["steps"]}
    assert steps["chat"] is True and steps["demo"] is True


def test_a_business_sees_what_is_left_to_set_up(admin):
    owner = owner_client(make_company(admin, demo=False, email="own@biz.test")["link"])
    setup = {s["key"]: s["done"] for s in owner.get("/api/overview").json()["setup"]}
    assert list(setup) == ["learn", "talk", "site", "channels", "social", "team"]
    assert setup["channels"] is False and setup["team"] is False and setup["learn"] is False


def test_the_app_page_always_loads_the_newest_script(admin):
    html = admin.get("/app").text
    assert "/static/app.js?v=" in html and "/static/ui.css?v=" in html


def test_every_script_file_is_valid(tmp_path):
    """One stray bracket once left the whole app on 'Loading'. Needs node; skipped where it is missing."""
    import shutil
    import subprocess
    from pathlib import Path

    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed here")
    for src in sorted((Path(__file__).resolve().parent.parent / "app" / "web" / "assets").glob("*.js")):
        copy = tmp_path / (src.stem + ".mjs")
        copy.write_bytes(src.read_bytes())
        out = subprocess.run([node, "--check", str(copy)], capture_output=True, text=True)
        assert out.returncode == 0, f"{src.name}: {out.stderr[:400]}"


def test_help_answers_how_do_i_questions_with_steps_and_the_right_page(admin, monkeypatch):
    from app import llm

    owner = owner_client(make_company(admin, demo=False, email="help@biz.test")["link"])
    topics = owner.get("/api/help").json()["topics"]
    assert len(topics) > 20 and all(t["link"].startswith("#") for t in topics)
    a = owner.post("/api/help", json={"question": "how do i connect whatsapp?"}).json()
    assert a["from"] == "guide" and a["title"] == "Connect WhatsApp" and a["link"] == "#connect/whatsapp" and len(a["steps"]) >= 3
    a = owner.post("/api/help", json={"question": "I want to post on Instagram every week"}).json()
    assert a["link"].startswith("#social")
    # nothing fits: the AI answers from the guide only; without the AI, our team helps
    monkeypatch.setattr(llm, "ask", lambda c, system, prompt, max_tokens=300: "1. Open Plan (#plan).")
    a = owner.post("/api/help", json={"question": "zzqx blorf"}).json()
    assert a["from"] == "ai" and a["link"] == "#plan"
    monkeypatch.setattr(llm, "ask", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no key")))
    assert owner.post("/api/help", json={"question": "zzqx blorf"}).json()["from"] == "none"
