"""Find businesses: five map sources, keys typed on the page, their website read, a demo and a pitch each."""

import json

import pytest

from test_app import admin, env, make_company, owner_client  # noqa: F401


@pytest.fixture()
def maps(monkeypatch):
    """The four map services, answering from memory. Remembers every request."""
    from app import prospects

    asked = []

    def answer(method, url, who, **kw):
        asked.append((who, url, kw))
        if "nominatim" in url:
            return [] if kw["params"]["q"] == "Nowhere" else [{"lat": "25.08", "lon": "55.14", "display_name": "Dubai Marina, Dubai"}]
        if who == "OpenStreetMap":
            return {"elements": [
                {"type": "node", "id": 11, "tags": {"name": "Marina Smile Dental", "phone": "+971 4 555 0101", "website": "www.marinasmile.ae",
                                                     "addr:street": "Marina Walk", "addr:city": "Dubai"}},
                {"type": "way", "id": 12, "tags": {"name": "Bay Family Clinic", "contact:phone": "04 555 0202"}},
                {"type": "node", "id": 13, "tags": {"amenity": "clinic"}}]}
        if who == "TomTom":
            if kw["params"]["key"] != "tt-key":
                raise prospects.SourceError("TomTom said: Forbidden")
            return {"results": [{"id": "t1", "poi": {"name": "Marina Smile Dental Centre", "phone": "+971 4 555 0101", "url": "marinasmile.ae/contact"},
                                 "address": {"freeformAddress": "Marina Walk, Dubai"}},
                                {"id": "t2", "poi": {"name": "Pearl Polyclinic", "phone": "+971 50 555 0303"}, "address": {"freeformAddress": "JBR"}}]}
        if who == "Geoapify":
            return {"features": [{"properties": {"name": "Bay Family Clinic", "place_id": "g1", "formatted": "Bay Avenue, Dubai",
                                                 "contact": {"phone": "+97145550202", "email": "info@bayfamily.ae"}, "datasource": {"raw": {}}}}]}
        if who == "Google":
            assert kw["headers"]["X-Goog-Api-Key"] == "g-key" and "in Dubai Marina" in kw["json"]["textQuery"]
            return {"places": [{"id": "ChIJ1", "displayName": {"text": "Pearl Polyclinic"}, "internationalPhoneNumber": "+971 50 555 0303",
                                "websiteUri": "https://pearlpoly.ae/home", "rating": 3.9, "userRatingCount": 22, "formattedAddress": "JBR, Dubai"}]}
        raise AssertionError(url)

    monkeypatch.setattr(prospects, "_json", answer)
    return asked


def find(admin, **more):
    return admin.post("/admin/prospects/search", json={"niche": "clinic", "place": "Dubai Marina", **more})


def test_the_free_map_finds_businesses_and_a_second_search_adds_nothing_twice(admin, maps, monkeypatch):
    first = admin.get("/admin/prospects").json()
    assert first["sources"] == {"osm": True, "google": False, "tomtom": False, "geoapify": False} and first["prospects"] == []
    out = find(admin, source="osm").json()
    assert (out["found"], out["added"], out["known"]) == (2, 2, 0) and out["sources"] == {"OpenStreetMap": "2 found"}
    again = find(admin, source="osm").json()
    assert (again["added"], again["known"]) == (0, 2)
    rows = {p["name"]: p for p in admin.get("/admin/prospects").json()["prospects"]}
    assert rows["Marina Smile Dental"]["website"] == "https://www.marinasmile.ae" and rows["Marina Smile Dental"]["phone"] == "+97145550101"
    assert rows["Bay Family Clinic"]["phone"] == "+97145550202" and rows["Bay Family Clinic"]["website"] == ""
    # a source without its key says so, and so does a place the map does not know
    assert "Add the TomTom key" in find(admin, source="tomtom").json()["detail"]
    assert "could not find" in admin.post("/admin/prospects/search", json={"niche": "clinic", "place": "Nowhere"}).json()["detail"]
    assert admin.post("/admin/prospects/search", json={"niche": "bakery", "place": "Dubai"}).status_code == 409
    # a busy map server says so; it never looks like "nothing found"
    from app import prospects

    real = prospects._json
    monkeypatch.setattr(prospects, "_json", lambda method, url, who, **kw: {} if who == "OpenStreetMap" else real(method, url, who, **kw))
    assert "busy right now" in find(admin, source="osm").json()["detail"]
    # only the platform admin
    owner = owner_client(make_company(admin, "Some Clinic", "clinic")["link"])
    assert owner.get("/admin/prospects").status_code == 403


def test_keys_are_typed_on_the_page_and_all_sources_merge_into_one_business_each(admin, maps):
    assert admin.put("/admin/prospects/keys", json={"tomtom": "bad-key", "geoapify": "geo-key", "google": "g-key"}).json()["sources"]["google"] is True
    out = find(admin).json()
    # TomTom refused its key: the others still answer
    assert out["sources"]["TomTom"] == "TomTom said: Forbidden" and out["sources"]["Google Maps"] == "2 found"
    assert admin.put("/admin/prospects/keys", json={"tomtom": "tt-key"}).status_code == 200   # the empty boxes keep their keys
    out = find(admin).json()
    assert out["sources"] == {"OpenStreetMap": "2 found", "TomTom": "4 found", "Geoapify": "1 found", "Google Maps": "2 found"}
    listed = admin.get("/admin/prospects").json()
    rows = {p["name"]: p for p in listed["prospects"]}
    assert sorted(rows) == ["Bay Family Clinic", "Marina Smile Dental", "Pearl Polyclinic"]   # 9 finds, 3 businesses
    assert rows["Bay Family Clinic"]["email"] == "info@bayfamily.ae" and rows["Bay Family Clinic"]["address"] == "Bay Avenue, Dubai"
    assert set(rows["Marina Smile Dental"]["source"]) == {"OpenStreetMap", "TomTom"}
    assert rows["Pearl Polyclinic"]["reviews"] == 22 and rows["Pearl Polyclinic"]["website"] == "https://pearlpoly.ae"
    assert "22 Google reviews" in rows["Pearl Polyclinic"]["angle"] or "no chat" in rows["Pearl Polyclinic"]["angle"]
    # keys never come back, and one can be removed
    assert "g-key" not in json.dumps(listed) and "geo-key" not in json.dumps(listed)
    from app.db import session
    from app.models import Setting

    with session() as db:
        assert "g-key" not in db.get(Setting, "key:google").value
    assert admin.request("DELETE", "/admin/prospects/keys/google", json={}).status_code == 200
    assert admin.get("/admin/prospects").json()["sources"]["google"] is False


def test_their_website_is_read_then_a_demo_and_a_pitch_are_made_once(admin, maps, monkeypatch):
    from app import reports, site_import

    find(admin, source="osm")
    page = ('<html><body><a href="mailto:reception@marinasmile.ae">Email</a> <img src="logo@2x.png"> '
            '<a href="https://wa.me/971501112233">WhatsApp</a><p>Call us to make an appointment.</p></body></html>')
    monkeypatch.setattr(site_import, "fetch", lambda url: page)
    assert admin.post("/admin/prospects/scan", json={"limit": 15}).json() == {"ok": True, "read": 2, "left": 0}
    rows = {p["name"]: p for p in admin.get("/admin/prospects").json()["prospects"]}
    smile, bay = rows["Marina Smile Dental"], rows["Bay Family Clinic"]
    assert smile["email"] == "reception@marinasmile.ae" and smile["whatsapp"] == "+971501112233" and not smile["has_chat"] and not smile["has_booking"]
    assert "no chat and no online booking" in smile["angle"] and bay["site_note"] == "No website" and "only reach you by phone" in bay["angle"]

    made = admin.post(f"/admin/prospects/{smile['id']}/demo", json={}).json()
    assert made["page"] == "https://crm.test/c/marina-smile-dental" and made["link"].startswith("https://crm.test/go/")
    assert made["page"] in made["text"] and made["link"] in made["text"] and "Marina Smile Dental" in made["text"] and "STOP" in made["text"]
    assert made["whatsapp"].startswith("https://wa.me/971501112233?text=")
    again = admin.post(f"/admin/prospects/{smile['id']}/demo", json={}).json()
    assert again["link"] == made["link"]   # pressing twice does not make a second demo
    theirs = owner_client(made["link"])
    assert theirs.get("/auth/me").json()["company"]["name"] == "Marina Smile Dental"
    row = [p for p in admin.get("/admin/prospects?status=demo").json()["prospects"]][0]
    assert row["opened"] == 1 and row["status"] == "demo"

    # the email goes once
    assert "not set up" in admin.post(f"/admin/prospects/{smile['id']}/email", json={}).json()["detail"]
    sent = []
    monkeypatch.setattr(reports, "mail_ready", lambda *a, **k: True)
    monkeypatch.setattr(reports, "send_mail", lambda to, subject, html, company=None: sent.append((to, subject, html)) or True)
    assert admin.post(f"/admin/prospects/{smile['id']}/email", json={}).status_code == 200
    assert sent[0][0] == ["reception@marinasmile.ae"] and f'<a href="{made["page"]}">' in sent[0][2]
    assert "already emailed" in admin.post(f"/admin/prospects/{smile['id']}/email", json={}).json()["detail"]
    assert "No email" in admin.post(f"/admin/prospects/{bay['id']}/email", json={}).json()["detail"]
    counts = admin.get("/admin/prospects").json()["counts"]
    assert counts["pitched"] == 1 and counts["new"] == 1
    # a skipped business stays skipped when the map finds it again
    assert admin.request("DELETE", f"/admin/prospects/{bay['id']}", json={}).status_code == 200
    find(admin, source="osm")
    assert [p["name"] for p in admin.get("/admin/prospects?status=skipped").json()["prospects"]] == ["Bay Family Clinic"]
    assert "PAGES.find = " in admin.get("/static/app.js").text
