"""Fill a business's workspace from its own website: services or listings with
prices, opening hours, address, and facts the agents should know.

The page is fetched safely (public addresses only) and read by the chat model,
which answers with JSON. Nothing is invented: what the site does not say stays empty.
"""

import ipaddress
import json
import re
import socket
from urllib.parse import urljoin, urlparse

import httpx
from sqlalchemy.orm import Session

from .config import settings
from .models import Company, Item
from .niches import niche

MAX_BYTES = 600_000
MAX_TEXT = 24_000


def _public(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            return False
    return bool(infos)


def fetch(url: str) -> str:
    """The page's HTML. Only http(s) on a public address; redirects are checked one by one."""
    if not re.match(r"^https?://", url, flags=re.I):
        url = "https://" + url
    for _ in range(4):
        parts = urlparse(url)
        if parts.scheme not in {"http", "https"} or not parts.hostname or not _public(parts.hostname):
            raise ValueError("That address cannot be read.")
        with httpx.Client(timeout=15, follow_redirects=False, headers={"User-Agent": "Mozilla/5.0 (compatible; site-reader)"}) as http:
            with http.stream("GET", url) as r:
                if r.status_code in {301, 302, 303, 307, 308} and r.headers.get("location"):
                    url = urljoin(url, r.headers["location"])
                    continue
                if r.status_code >= 400:
                    raise ValueError(f"The website answered {r.status_code}.")
                raw = b""
                for chunk in r.iter_bytes():
                    raw += chunk
                    if len(raw) > MAX_BYTES:
                        break
                return raw.decode(r.encoding or "utf-8", errors="replace")
    raise ValueError("Too many redirects.")


def to_text(page: str) -> str:
    page = re.sub(r"(?is)<(script|style|noscript|svg|head)[^>]*>.*?</\1>", " ", page)
    page = re.sub(r"(?i)<(br|/p|/div|/li|/h\d|/tr|/section)[^>]*>", "\n", page)
    page = re.sub(r"<[^>]+>", " ", page)
    page = re.sub(r"&nbsp;|&#160;", " ", page).replace("&amp;", "&")
    lines = [re.sub(r"\s+", " ", x).strip() for x in page.splitlines()]
    return "\n".join(x for x in lines if x)[:MAX_TEXT]


ASK = """Below is the text of the website of "{name}", a {business}. Read it and answer with ONE JSON object and nothing else:

{{
  "address": "street address or empty",
  "phone": "main phone or empty",
  "hours": {{"0": [["09:00","18:00"]], ...}},   // Monday = "0" ... Sunday = "6", 24-hour times; omit closed days; {{}} if the site does not say
  "people": ["names of {resources} that take bookings, if listed"],
  "items": [{{"title": "...", "price": 0, "price_note": "", "category": "", "minutes": 0, "details": {{}}}}],   // the {items} offered, at most 40
  "knowledge": "facts customers ask about: location, parking, payment, insurance, policies, delivery, offers. Plain sentences, one per line."
}}

Rules: use only what the text says. price is a whole number in {currency} without symbols (0 if not shown). price_note is one of "", "from", "per year", "per month", "per day", "per session".
minutes is the length of a booking when the site says it. details may use these keys only: {detail_keys}.

WEBSITE TEXT:
{text}"""


def extract(company: Company, text: str, client=None) -> dict:  # noqa: ANN001
    n = niche(company.niche)
    if client is None:
        import anthropic

        client = anthropic.Anthropic(api_key=settings().anthropic_api_key, max_retries=2, timeout=120)
    prompt = ASK.format(name=company.name, business=n.business, resources=n.resources.lower(), items=n.items.lower(),
                        detail_keys=", ".join(f["key"] for f in n.item_fields), text=text, currency=company.currency or "AED")
    r = client.messages.create(model=settings().chat_model, max_tokens=8000, messages=[{"role": "user", "content": prompt}])
    words = "".join(b.text for b in r.content if b.type == "text")
    m = re.search(r"\{.*\}", words, flags=re.S)
    if not m:
        raise ValueError("The website could not be understood.")
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError as exc:
        raise ValueError("The website could not be understood.") from exc


def apply(db: Session, company: Company, data: dict, replace_items: bool = True) -> dict:
    """Put what was found on the company. Returns counts, in words for the screen."""
    from .routes.desk import _clean_hours

    n = niche(company.niche)
    keys = {f["key"] for f in n.item_fields}
    if str(data.get("address") or "").strip():
        company.address = str(data["address"])[:300]
    if str(data.get("phone") or "").strip() and not company.phone:
        company.phone = str(data["phone"])[:40]
    hours = _clean_hours(data.get("hours") if isinstance(data.get("hours"), dict) else {})
    if hours:
        company.hours = hours
    people = [str(p).strip()[:80] for p in (data.get("people") or []) if str(p).strip()][:30]
    if people:
        company.resources = people
    if str(data.get("knowledge") or "").strip():
        company.knowledge = str(data["knowledge"])[:20000]
    items = [i for i in (data.get("items") or []) if isinstance(i, dict) and str(i.get("title") or "").strip()][:40]
    if items and replace_items:
        for old in list(db.query(Item).filter(Item.company_id == company.id)):
            db.delete(old)
    for i in items:
        try:
            price, minutes = max(0, int(float(i.get("price") or 0))), max(0, min(1440, int(float(i.get("minutes") or 0))))
        except (TypeError, ValueError):
            price, minutes = 0, 0
        note = str(i.get("price_note") or "")
        db.add(Item(company_id=company.id, title=str(i["title"])[:200], price=price, minutes=minutes, category=str(i.get("category") or "")[:60],
                    price_note=note if note in {"", "from", "per year", "per month", "per day", "per session"} else "",
                    details={k: str(v)[:200] for k, v in (i.get("details") or {}).items() if k in keys and v} if isinstance(i.get("details"), dict) else {}))
    return {"items": len(items), "hours": bool(hours), "people": len(people), "knowledge": bool(str(data.get("knowledge") or "").strip())}


def read_into(db: Session, company: Company, url: str, client=None) -> dict:  # noqa: ANN001
    if not settings().anthropic_api_key and client is None:
        raise ValueError("The chat AI key is needed to read a website.")
    text = to_text(fetch(url))
    if len(text) < 200:
        raise ValueError("The website has too little text to read (it may need a browser to show its content).")
    return apply(db, company, extract(company, text, client))
