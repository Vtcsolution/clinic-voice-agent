"""Find businesses to sell to: clinics, salons, agencies and car companies around a town,
from five map sources. Each one found can get a demo of its own and a pitch.

Sources: OpenStreetMap (free, no key), TomTom and Geoapify (free keys), Google Maps (a key
with billing). Keys are typed on the Find businesses page and kept encrypted; a key in
.env (GOOGLE_PLACES_API_KEY, TOMTOM_API_KEY, GEOAPIFY_API_KEY) works too.
"""

import logging
import os
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlparse

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import crm
from .config import settings
from .models import Prospect, Setting
from .niches import niche
from .security import decrypt, encrypt, signed

log = logging.getLogger("prospects")
AGENT = "business-finder/1.0"
SOURCES = {"osm": "OpenStreetMap", "tomtom": "TomTom", "geoapify": "Geoapify", "google": "Google Maps"}
KEYED = {"google": "GOOGLE_PLACES_API_KEY", "tomtom": "TOMTOM_API_KEY", "geoapify": "GEOAPIFY_API_KEY"}
OVERPASS = ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
            "https://overpass.private.coffee/api/interpreter")
NOMINATIM = "https://nominatim.openstreetmap.org/search"
GOOGLE_URL = "https://places.googleapis.com/v1/places:searchText"
TOMTOM_URL = "https://api.tomtom.com/search/2/poiSearch/{q}.json"
GEOAPIFY_URL = "https://api.geoapify.com/v2/places"

# what to look for, per niche and per source
LOOK: dict[str, dict] = {
    "clinic": {"words": ["medical clinic", "dental clinic"], "osm": ['"amenity"~"^(clinic|doctors|dentist)$"'],
               "geoapify": "healthcare.clinic_or_praxis,healthcare.dentist"},
    "salon": {"words": ["beauty salon", "spa"], "osm": ['"shop"~"^(hairdresser|beauty)$"', '"leisure"="spa"'],
              "geoapify": "service.beauty"},
    "real_estate": {"words": ["real estate agency"], "osm": ['"office"="estate_agent"'], "geoapify": "service.estate_agent"},
    "cars": {"words": ["car rental", "car dealer"], "osm": ['"amenity"="car_rental"', '"shop"="car"'],
             "geoapify": "rental.car,commercial.vehicle"},
    "services": {"words": ["company"], "osm": ['"office"~"^(company|consulting|it|lawyer|accountant|insurance)$"'],
                 "geoapify": "office.company,office.consulting,office.lawyer,office.accountant,office.insurance"},
}


class SourceError(Exception):
    """A source could not answer; the words are for the screen."""


# ------------------------------------------------------------------ keys

def key_of(db: Session, source: str) -> str:
    row = db.get(Setting, f"key:{source}")
    return (decrypt(row.value) if row and row.value else "") or os.getenv(KEYED[source], "").strip()


def set_key(db: Session, source: str, value: str) -> None:
    row = db.get(Setting, f"key:{source}")
    if row:
        row.value = encrypt(value.strip())
    else:
        db.add(Setting(key=f"key:{source}", value=encrypt(value.strip())))


def ready(db: Session) -> dict[str, bool]:
    return {"osm": True, **{s: bool(key_of(db, s)) for s in KEYED}}


# ------------------------------------------------------------------ talking to the sources

def _json(method: str, url: str, who: str, **kw) -> dict:  # noqa: ANN003
    try:
        r = httpx.request(method, url, timeout=45, **kw)
    except httpx.HTTPError as exc:
        raise SourceError(f"{who} did not answer. Try again in a minute.") from exc
    try:
        data = r.json() if r.content else {}
    except ValueError:
        data = {}
    if r.status_code >= 400:
        err = data.get("error") if isinstance(data, dict) else None
        why = (err.get("message") if isinstance(err, dict) else err) or (data.get("message") if isinstance(data, dict) else None) or \
              (data.get("detailedError") or {}).get("message") if isinstance(data, dict) else None
        raise SourceError(f"{who} said: {why or r.status_code}")
    return data if isinstance(data, (dict, list)) else {}


def where(place: str, country: str) -> dict:
    """The middle of a town or an area (OpenStreetMap's place search: free, no key)."""
    found = _json("GET", NOMINATIM, "The map", params={"q": place, "format": "jsonv2", "limit": 1, "countrycodes": country.lower()},
                  headers={"User-Agent": AGENT})
    if not found:
        raise SourceError(f"We could not find {place}. Try a nearby area or the city name.")
    return {"lat": float(found[0]["lat"]), "lng": float(found[0]["lon"]), "name": found[0].get("display_name", place)}


def _site(url: str | None) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    if "://" not in url:
        url = "https://" + url
    host = (urlparse(url).hostname or "").lower()
    if not host or "." not in host or any(x in host for x in ("facebook.com", "instagram.com", "linktr.ee", "wa.me", "google.", "tiktok.com")):
        return ""
    return f"https://{host}"


def _row(source: str, name: str, **more) -> dict:  # noqa: ANN003
    return {"source": source, "name": (name or "").strip()[:160], "phone": "", "email": "", "website": "", "address": "", "place_id": "",
            "rating": 0.0, "reviews": 0, **{k: v for k, v in more.items() if v}}


def osm(n: str, here: dict, radius_km: int) -> list[dict]:
    r = radius_km * 1000
    parts = "".join(f"nwr[{f}][name](around:{r},{here['lat']},{here['lng']});" for f in LOOK[n]["osm"])
    query = f"[out:json][timeout:40];({parts});out center tags 400;"
    data = None
    for server in (*OVERPASS, OVERPASS[0]):   # the free servers are often busy: try each, then the first once more
        try:
            got = _json("POST", server, "OpenStreetMap", data={"data": query}, headers={"User-Agent": AGENT})
        except SourceError:
            continue
        if isinstance(got, dict) and isinstance(got.get("elements"), list):   # a broken server answers 200 with an error page
            data = got
            break
    if data is None:
        raise SourceError("OpenStreetMap is busy right now. Try again in a minute, or use another source.")
    out = []
    for e in data.get("elements") or []:
        t = e.get("tags") or {}
        address = ", ".join(x for x in (" ".join(y for y in (t.get("addr:housenumber"), t.get("addr:street")) if y), t.get("addr:suburb"),
                                        t.get("addr:city")) if x)
        out.append(_row("osm", t.get("name:en") or t.get("name") or "", phone=t.get("phone") or t.get("contact:phone") or t.get("contact:mobile"),
                        email=t.get("email") or t.get("contact:email"), website=_site(t.get("website") or t.get("contact:website")),
                        address=address, place_id=f"osm:{e.get('type', 'n')[0]}{e.get('id')}"))
    return out


def tomtom(n: str, here: dict, radius_km: int, key: str, country: str) -> list[dict]:
    out = []
    for words in LOOK[n]["words"]:
        data = _json("GET", TOMTOM_URL.format(q=quote(words)), "TomTom", params={
            "key": key, "lat": here["lat"], "lon": here["lng"], "radius": radius_km * 1000, "limit": 100, "countrySet": country})
        for r in data.get("results") or []:
            poi = r.get("poi") or {}
            out.append(_row("tomtom", poi.get("name") or "", phone=poi.get("phone"), website=_site(poi.get("url")),
                            address=(r.get("address") or {}).get("freeformAddress"), place_id=f"tomtom:{r.get('id')}"))
    return out


def geoapify(n: str, here: dict, radius_km: int, key: str) -> list[dict]:
    data = _json("GET", GEOAPIFY_URL, "Geoapify", params={
        "categories": LOOK[n]["geoapify"], "filter": f"circle:{here['lng']},{here['lat']},{radius_km * 1000}", "limit": 300, "apiKey": key})
    out = []
    for f in data.get("features") or []:
        p = f.get("properties") or {}
        raw = (p.get("datasource") or {}).get("raw") or {}
        contact = p.get("contact") or {}
        out.append(_row("geoapify", p.get("name") or "", phone=contact.get("phone") or raw.get("phone") or raw.get("contact:phone"),
                        email=contact.get("email") or raw.get("email") or raw.get("contact:email"),
                        website=_site(p.get("website") or raw.get("website") or raw.get("contact:website")),
                        address=p.get("formatted") or p.get("address_line2"), place_id=f"geoapify:{p.get('place_id', '')[:60]}"))
    return out


def google(n: str, place: str, key: str, country: str, pages: int = 2) -> list[dict]:
    headers = {"X-Goog-Api-Key": key, "X-Goog-FieldMask": "places.id,places.displayName,places.websiteUri,places.internationalPhoneNumber,"
                                                          "places.formattedAddress,places.rating,places.userRatingCount,nextPageToken"}
    out = []
    for words in LOOK[n]["words"]:
        token = None
        for _ in range(pages):
            body = {"textQuery": f"{words} in {place}"[:200], "regionCode": country, "pageSize": 20}
            if token:
                body["pageToken"] = token
            data = _json("POST", GOOGLE_URL, "Google", headers=headers, json=body)
            for p in data.get("places") or []:
                out.append(_row("google", (p.get("displayName") or {}).get("text") or "", phone=p.get("internationalPhoneNumber"),
                                website=_site(p.get("websiteUri")), address=p.get("formattedAddress"), place_id=f"google:{p.get('id')}",
                                rating=float(p.get("rating") or 0), reviews=int(p.get("userRatingCount") or 0)))
            token = data.get("nextPageToken")
            if not token:
                break
    return out


# ------------------------------------------------------------------ one search

def key_for(row: dict, city: str) -> str:
    """What makes two finds the same business: its website, else its phone, else its name in that town."""
    if row.get("website"):
        return "w:" + (urlparse(row["website"]).hostname or "").removeprefix("www.")
    digits = crm.phone_norm(row.get("phone") or "")
    if len(digits) >= 8:
        return "p:" + digits
    return "n:" + re.sub(r"[^a-z0-9]+", "", f"{row['name']}{city}".lower())[:150]


def search(db: Session, *, niche_key: str, place: str, source: str = "all", radius_km: int = 10, country: str = "AE") -> dict:
    """Find businesses and keep the new ones. Returns how many were found and added, and what each source said."""
    if niche_key not in LOOK:
        raise SourceError("Pick a kind of business.")
    place = place.strip()
    if len(place) < 2:
        raise SourceError("Type a town or an area, e.g. Dubai Marina.")
    have = ready(db)
    wanted = [s for s in SOURCES if have[s]] if source == "all" else [source]
    if source != "all" and (source not in SOURCES or not have[source]):
        raise SourceError(f"Add the {SOURCES.get(source, source)} key first." if source in SOURCES else "Unknown source.")
    here = where(place, country)
    found, said = [], {}
    for s in wanted:
        try:
            rows = (osm(niche_key, here, radius_km) if s == "osm" else tomtom(niche_key, here, radius_km, key_of(db, s), country) if s == "tomtom"
                    else geoapify(niche_key, here, radius_km, key_of(db, s)) if s == "geoapify" else google(niche_key, place, key_of(db, s), country))
            rows = [r for r in rows if r["name"]]
            said[s] = f"{len(rows)} found"
            found += rows
        except SourceError as exc:
            said[s] = str(exc)
            if source != "all":
                raise
    added = updated = 0
    seen: dict[str, Prospect] = {}
    for r in found:
        k = key_for(r, place)
        p = seen.get(k) or db.scalar(select(Prospect).where(Prospect.key == k))
        if p is None:
            p = Prospect(key=k, niche=niche_key, city=place[:80], country=country, name=r["name"], source=r["source"])
            db.add(p)
            added += 1
        elif k not in seen:
            updated += 1
        seen[k] = p
        # a second source fills what the first did not know
        p.phone = p.phone or (("+" + crm.phone_norm(r["phone"], _dial(country))) if crm.phone_norm(r.get("phone") or "") else "")
        p.email, p.website, p.address = p.email or r["email"][:200], p.website or r["website"][:300], p.address or r["address"][:300]
        p.place_id = p.place_id or r["place_id"][:120]
        if r["reviews"]:
            p.rating, p.reviews = r["rating"], r["reviews"]
        if r["source"] not in p.source.split(","):
            p.source = f"{p.source},{r['source']}"[:60]
    db.flush()
    return {"found": len(found), "added": added, "known": updated, "sources": {SOURCES[s]: said[s] for s in said}, "place": here["name"]}


def _dial(country: str) -> str:
    return {"AE": "971", "SA": "966", "QA": "974", "KW": "965", "BH": "973", "OM": "968", "GB": "44", "US": "1"}.get(country.upper(), "971")


# ------------------------------------------------------------------ reading their website

MAIL = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,180}\.[A-Za-z]{2,12}")
BAD_MAIL = ("sentry", "wixpress", "example.", "yourdomain", "noreply", "no-reply", ".png", ".jpg", ".webp", ".svg", ".gif", "godaddy", "domain.com")
WA = re.compile(r"(?:wa\.me/|api\.whatsapp\.com/send\?phone=|whatsapp://send\?phone=)\+?(\d{8,15})")
CHAT = ("tawk.to", "intercom", "crisp.chat", "tidio", "zdassets", "zendesk", "drift.com", "livechat", "hubspot", "freshchat", "widget.js",
        "chat-widget", "respond.io", "wati.io", "landbot", "manychat", "chatbot")
BOOKING = ("calendly", "fresha", "booksy", "setmore", "okadoc", "practo", "acuityscheduling", "simplybook", "vagaro", "mindbody", "zocdoc",
           "book-appointment", "book-online", "booking-form", "appointment-form", "book an appointment", "book now", "online booking")


def scan(p: Prospect) -> None:
    """Read their home page: email, WhatsApp number, and whether they already have chat or online booking."""
    from . import site_import

    if not p.website:
        p.scanned, p.site_note = True, "No website"
        return
    try:
        page = site_import.fetch(p.website)
    except Exception as exc:  # noqa: BLE001
        p.scanned, p.site_note = True, f"Website did not open: {str(exc)[:80]}"
        return
    low = page.lower()
    host = (urlparse(p.website).hostname or "").removeprefix("www.")
    mails = [m for m in dict.fromkeys(MAIL.findall(page)) if not any(b in m.lower() for b in BAD_MAIL)]
    mails.sort(key=lambda m: (not m.lower().endswith(host), not m.lower().startswith(("info", "hello", "contact", "sales", "reception", "booking"))))
    if mails and not p.email:
        p.email = mails[0][:200]
    wa = WA.search(page)
    if wa:
        p.whatsapp = "+" + wa.group(1)
    p.has_chat = any(x in low for x in CHAT)
    p.has_booking = any(x in low for x in BOOKING)
    p.scanned, p.site_note = True, ""


def angle(p: Prospect) -> str:
    """The one reason this business should care, from what we know about it."""
    if not p.website:
        return "Customers can only reach you by phone, so every call you miss after hours is a customer who calls the next name on the map."
    if p.scanned and not p.has_chat and not p.has_booking:
        return "Your website has no chat and no online booking, so anyone who visits in the evening has to wait until morning, and most do not."
    if p.reviews and (p.reviews < 40 or p.rating < 4.3):
        return (f"You have {p.reviews} Google reviews. The system asks every happy customer for one by itself, "
                "and keeps unhappy ones private for you to fix.")
    if p.scanned and not p.has_chat:
        return "People can book on your site, but nobody answers their questions there. The AI answers at once and then books them."
    return "Leads from ads and WhatsApp are answered within one minute, day and night, and followed up until they book."


def pitch(p: Prospect, page: str = "", link: str = "") -> dict:
    """The message to send: for WhatsApp by hand, and as an email."""
    n = niche(p.niche)
    brand = settings().brand
    lines = [f"Hi, this is {brand}. I made a private demo for {p.name}: an AI receptionist that answers your calls, WhatsApp and website chat "
             f"day and night, and books {n.bookings.lower()} for you.", angle(p)]
    if page:
        lines.append(f"Talk to it here (it already answers as {p.name}): {page}")
    if link:
        lines.append(f"Your dashboard, no password needed: {link}")
    lines.append("Shall I show you in 10 minutes? If this is not for you, reply STOP and I will not write again.")
    text = "\n\n".join(lines)
    html = "".join(f"<p style=\"font:15px/1.6 Arial,sans-serif;color:#12262b;margin:0 0 14px\">{_esc(x)}</p>" for x in lines)
    number = crm.phone_norm(p.whatsapp or p.phone, _dial(p.country))
    return {"text": text, "html": html, "subject": f"A private AI receptionist demo for {p.name}",
            "whatsapp": f"https://wa.me/{number}?text={quote(text)}" if len(number) >= 10 else "", "angle": angle(p)}


def _esc(text: str) -> str:
    out = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return re.sub(r"(https://[^\s<]+)", r'<a href="\1">\1</a>', out)


# ------------------------------------------------------------------ email: was it opened, and the best time to send

UAE = timezone(timedelta(hours=4))
BEST_DAYS, BEST_HOUR = (1, 2, 3), 10     # Tuesday to Thursday, 10 in the morning: when a business owner reads email


def best_time(now: datetime | None = None) -> datetime:
    """The next Tuesday, Wednesday or Thursday at 10 AM, UAE time."""
    here = (now or datetime.now(timezone.utc)).astimezone(UAE)
    at = here.replace(hour=BEST_HOUR, minute=0, second=0, microsecond=0)
    while at <= here or at.weekday() not in BEST_DAYS:
        at += timedelta(days=1)
    return at.astimezone(timezone.utc)


def tracked(html: str, p: Prospect) -> str:
    """The email with a tiny picture at the end: when it loads, the email was opened."""
    return html + f'<img src="{settings().public_base_url}/o/{signed("open", p.id)}.gif" width="1" height="1" alt="" style="display:none">'


def send_due(db: Session, limit: int = 20) -> int:
    """Send the pitches whose time has come. One that fails is taken out of the line, so it is not tried for ever."""
    from . import reports

    now, sent = datetime.now(timezone.utc), 0
    for p in db.scalars(select(Prospect).where(Prospect.send_at.is_not(None), Prospect.send_at <= now).limit(limit)):
        p.send_at = None
        if p.emailed_at or not p.email or not p.queued_html:
            continue
        try:
            if not reports.send_mail([p.email], p.queued_subject, p.queued_html):
                continue
        except Exception as exc:  # noqa: BLE001
            log.warning("queued pitch to prospect %s was not sent: %s", p.id, exc)
            continue
        p.emailed_at, p.queued_html = now, ""
        if p.status in {"new", "demo"}:
            p.status = "pitched"
        sent += 1
    return sent
