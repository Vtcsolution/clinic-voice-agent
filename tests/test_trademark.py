"""The trademark niche: a free brand name check that turns a visitor into a lead with the result on them."""

import json

from test_app import admin, company_row, env, make_company, owner_client  # noqa: F401


def records(monkeypatch, marks):
    from app import trademark

    asked = []
    monkeypatch.setattr(trademark, "_get", lambda url: (asked.append(url) or {"count": len(marks), "trademarks": [
        {"wordmark": m, "owner": f"{m} Holdings LLC", "status": "Registered", "description": "Coffee; cafe services", "serialnumber": "9000000" + str(i)}
        for i, m in enumerate(marks)]}))
    return asked


def test_how_close_two_names_are():
    from app.trademark import closeness

    assert closeness("Northwind Coffee", "NORTHWIND COFFEE") == 2 and closeness("Northwind", "Northwinds") == 2
    assert closeness("Northwind", "Northwind Roasters") == 1 and closeness("Lumen Fitnes", "Lumen Fitness") == 1
    assert closeness("Northwind", "Southbank") == 0 and closeness("", "Anything") == 0 and closeness("Sun", "Sunrise Foods") == 0


def test_a_trademark_firm_gets_its_own_words_prices_in_dollars_and_a_name_check_page(admin):
    out = make_company(admin, "Mark Works", "trademark")
    owner = owner_client(out["link"])
    me = owner.get("/auth/me").json()["company"]
    assert me["currency"] == "USD" and me["name_check"] and me["words"]["booking"] == "Consultation"
    assert [s["label"] for s in me["stages"]][:3] == ["New", "Name checked", "Call booked"]
    people = owner.get("/api/contacts").json()["contacts"]
    assert len(people) == 4 and any(p["phone"] == "+14155550141" for p in people)
    assert sorted(i["price"] for i in owner.get("/api/items").json()["items"]) == [0, 199, 995]
    assert "Is your brand name at risk?" in admin.get("/check/mark-works").text
    assert admin.get("/api/public/business/mark-works").json()["name_check"] is True
    # other kinds of business have no such page behind them
    clinic = company_row(make_company(admin, "Plain Clinic", "clinic")["id"])
    r = admin.post(f"/check/{clinic.chat_key}/run", json={"brand": "Anything", "name": "Sam Lee", "email": "sam@example.com"})
    assert r.status_code == 404


def test_a_name_check_shows_the_risk_and_makes_a_lead_with_the_result(admin, monkeypatch):
    out = make_company(admin, "Mark Factory Demo", "trademark")
    owner = owner_client(out["link"])
    company = company_row(out["id"])
    path = f"/check/{company.chat_key}/run"
    form = {"brand": "Northwind Coffee", "name": "Megan Fox", "email": "megan@northwind.test", "industry": "coffee roaster", "ad": "Founders March"}
    # no records account yet: the visitor is told we will check, and the team gets the job
    first = admin.post(path, json=form).json()
    assert first["risk"] == "unknown" and "saved your request" in first["words"]
    lead = owner.get("/api/contacts?q=megan@northwind.test").json()["contacts"][0]
    tasks = owner.get(f"/api/contacts/{lead['id']}").json()["tasks"]
    assert any("Check the name Northwind Coffee by hand" in t["title"] for t in tasks)

    assert admin.put("/admin/keys/trademark", json={"username": "acct-user", "password": "acct-pass"}).status_code == 200
    assert any(k["name"].startswith("Trademark records") and k["on"] for k in admin.get("/admin/platform").json()["keys"])
    assert "acct-pass" not in json.dumps(admin.get("/admin/platform").json())
    asked = records(monkeypatch, ["NORTHWIND COFFEE", "Northwind Coffee Roasters", "Southbank Tea"])
    high = admin.post(path, json=form).json()
    assert high["risk"] == "high" and high["total"] == 2 and high["matches"][0] == {
        "mark": "NORTHWIND COFFEE", "owner": "NORTHWIND COFFEE Holdings LLC", "status": "Registered", "description": "Coffee; cafe services",
        "serial": "90000000", "same": True}
    assert asked[0].endswith("/trademarks/trademark/Northwind%20Coffee/status/active/start/1/username/acct-user/password/acct-pass")
    c = owner.get(f"/api/contacts/{lead['id']}").json()["contact"]
    assert c["stage"] == "checked" and c["lead_status"] == "hot" and c["source"] == "ad" and c["ad"] == "Founders March"
    assert c["details"]["brand"] == "Northwind Coffee" and c["details"]["risk"] == "high" and c["details"]["industry"] == "coffee roaster"
    assert len(owner.get("/api/contacts?q=megan@northwind.test").json()["contacts"]) == 1   # the same person, not a second lead

    records(monkeypatch, ["Lumen Fitness Club"])
    medium = admin.post(path, json={"brand": "Lumen Fitness", "name": "Dan Roy", "email": "dan@lumen.test"}).json()
    assert medium["risk"] == "medium" and not medium["matches"][0]["same"]
    records(monkeypatch, ["Completely Different"])
    low = admin.post(path, json={"brand": "Zyxo Labs", "name": "Ann Poe", "email": "ann@zyxo.test"}).json()
    assert low["risk"] == "low" and low["matches"] == [] and "not a clearance" in low["words"]
    # a robot gets nothing and makes no lead; a person must leave a way to be reached
    assert admin.post(path, json={**form, "name": "Robot", "email": "bot@x.test", "website": "http://spam"}).json()["risk"] == "unknown"
    assert owner.get("/api/contacts?q=bot@x.test").json()["contacts"] == []
    assert admin.post(path, json={"brand": "No Contact", "name": "Sam Lee"}).status_code == 422


def test_the_result_is_emailed_and_a_records_outage_never_loses_the_lead(admin, monkeypatch):
    from app import reports, trademark

    out = make_company(admin, "Mail Marks", "trademark")
    owner = owner_client(out["link"])
    company = company_row(out["id"])
    admin.put("/admin/keys/trademark", json={"username": "u1", "password": "p1"})
    sent = []
    monkeypatch.setattr(reports, "mail_ready", lambda: True)
    monkeypatch.setattr(reports, "send_mail", lambda to, subject, html: sent.append((to, subject, html)) or True)
    records(monkeypatch, ["Brightside <b>Bakery</b>"])
    r = admin.post(f"/check/{company.chat_key}/run", json={"brand": "Brightside Bakery", "name": "Ida Moss", "email": "ida@bright.test"}).json()
    assert r["risk"] == "medium"
    to, subject, html = sent[0]
    assert to == ["ida@bright.test"] and subject == "Your name check: Brightside Bakery" and "https://crm.test/c/mail-marks" in html
    assert "&lt;b&gt;Bakery" in html and "not a legal opinion" in html

    def down(url):
        raise trademark.CheckError("The trademark records did not answer.")

    monkeypatch.setattr(trademark, "_get", down)
    r = admin.post(f"/check/{company.chat_key}/run", json={"brand": "Offline Name", "name": "Joe Hill", "email": "joe@off.test"}).json()
    assert r["risk"] == "unknown"
    assert owner.get("/api/contacts?q=joe@off.test").json()["contacts"][0]["stage"] == "checked"
