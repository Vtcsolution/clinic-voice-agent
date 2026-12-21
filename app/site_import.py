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


def to_text(page: str, limit: int = MAX_TEXT) -> str:
    page = re.sub(r"(?is)<(script|style|noscript|svg|head)[^>]*>.*?</\1>", " ", page)
    page = re.sub(r"(?i)<(br|/?p|/?div|/?li|/?h\d|/?tr|/?td|/?th|/?section|/?nav|/?header|/?footer|/?ul|/?ol|/?table|/?article|/?aside|/?main|/?form)\b[^>]*>", "\n", page)
    page = re.sub(r"<[^>]+>", " ", page)
    page = re.sub(r"&nbsp;|&#160;", " ", page).replace("&amp;", "&")
    lines = [re.sub(r"\s+", " ", x).strip() for x in page.splitlines()]
    return "\n".join(x for x in lines if x)[:limit]


# ---------- the whole website, every page, not only the first one ----------

MAX_PAGES = 60          # pages read per website
SITE_TEXT = 160_000     # characters of all pages together handed to the model
SITE_SECONDS = 100      # no new page is started after this; the model still reads what came in
_FILES = re.compile(r"\.(jpe?g|png|gif|webp|svg|ico|bmp|pdf|zip|rar|7z|mp4|mp3|wav|mov|avi|webm|docx?|xlsx?|pptx?|csv|css|js|json|xml|rss|woff2?|ttf|eot)$", re.I)
_SKIP = re.compile(r"/(wp-admin|wp-login|wp-json|wp-content|cart|basket|checkout|my-account|account|login|log-in|signin|sign-in|register|"
                   r"signup|feed|tag|tags|author|search|cdn-cgi|xmlrpc)(/|$|\.)|[?&](replytocom|add-to-cart|share|s|p|page_id|attachment_id)=", re.I)
_USEFUL = re.compile(r"about|service|treatment|price|pricing|fee|cost|menu|product|shop|package|plan|team|staff|doctor|contact|location|"
                     r"hour|book|appoint|faq|question|offer|insurance|policy|delivery|rent|fleet|listing|propert|course|class", re.I)


def _host(h: str | None) -> str:
    h = (h or "").lower()
    return h[4:] if h.startswith("www.") else h


def _clean_url(base: str, href: str) -> str | None:
    href = (href or "").strip().replace("&amp;", "&")
    if not href or href.startswith(("#", "mailto:", "tel:", "javascript:", "data:", "whatsapp:", "sms:")):
        return None
    u = urlparse(urljoin(base, href))
    if u.scheme not in {"http", "https"} or not u.hostname:
        return None
    path = re.sub(r"/{2,}", "/", u.path or "/")
    query = f"?{u.query}" if u.query else ""
    if _FILES.search(path) or _SKIP.search(path + query):
        return None
    if len(path) > 1:
        path = path.rstrip("/")
    return f"{u.scheme}://{u.netloc.lower()}{path}{query}"


def _links(base: str, page: str) -> list[str]:
    found = re.findall(r"""(?is)<a\b[^>]*?\bhref\s*=\s*["']([^"']+)["']""", page)
    return [u for u in (_clean_url(base, h) for h in found) if u]


def _sitemap(start: str) -> list[str]:
    """Pages the site lists in its sitemap (one level of sitemap indexes). Nothing when it has none."""
    root = f"{urlparse(start).scheme}://{urlparse(start).netloc}"
    out: list[str] = []
    todo, seen = [root + "/sitemap.xml", root + "/sitemap_index.xml"], set()
    while todo and len(seen) < 8 and len(out) < 500:
        url = todo.pop(0)
        if url in seen:
            continue
        seen.add(url)
        try:
            xml = fetch(url)
        except Exception:  # noqa: BLE001  no sitemap is normal
            continue
        if "<loc>" not in xml:
            continue
        for loc in re.findall(r"<loc>\s*(?:<!\[CDATA\[)?\s*([^<\s\]]+)", xml):
            loc = loc.replace("&amp;", "&")
            if re.search(r"\.xml(\.gz)?(\?|$)", loc, re.I):
                todo.append(loc)
            else:
                out.append(loc)
    return out


def _rank(url: str) -> tuple[int, int]:
    path = urlparse(url).path
    return (0 if _USEFUL.search(path) else 1, path.count("/") * 100 + len(path))


def read_site(url: str) -> tuple[str, list[str]]:
    """Every page of the website we can reach (its links and its sitemap), as one text, and the pages read.
    The first page must open; a page that fails later is left out."""
    import time
    from concurrent.futures import ThreadPoolExecutor

    if not re.match(r"^https?://", url, flags=re.I):
        url = "https://" + url
    first = fetch(url)  # raises when the site cannot be read at all
    home = _host(urlparse(url).hostname)
    same = lambda u: _host(urlparse(u).hostname) == home  # noqa: E731
    start = _clean_url(url, url) or url
    pages: dict[str, str] = {start: first}
    queue: list[str] = []
    seen = {start}

    def add(urls: list[str]) -> None:
        for u in urls:
            u = _clean_url(u, u) if u.startswith("http") else None
            if u and u not in seen and same(u):
                seen.add(u)
                queue.append(u)

    add(_links(url, first))
    try:
        add(_sitemap(url))
    except Exception:  # noqa: BLE001
        pass
    began = time.monotonic()

    def get(u: str) -> tuple[str, str | None]:
        try:
            return u, fetch(u)
        except Exception:  # noqa: BLE001  a broken page is skipped
            return u, None

    with ThreadPoolExecutor(max_workers=8) as pool:
        while queue and len(pages) < MAX_PAGES and time.monotonic() - began < SITE_SECONDS:
            queue.sort(key=_rank)
            batch, queue[:] = queue[: min(8, MAX_PAGES - len(pages))], queue[min(8, MAX_PAGES - len(pages)):]
            for u, html in pool.map(get, batch):
                if html and "<" in html:
                    pages[u] = html
                    add(_links(u, html))

    # The menu, header and footer repeat on every page: kept once, from the first page.
    texts = {u: to_text(h, 40_000) for u, h in pages.items()}
    counts: dict[str, int] = {}
    for t in texts.values():
        for line in set(t.splitlines()):
            counts[line] = counts.get(line, 0) + 1
    repeated = {line for line, n in counts.items() if n >= 3 and n >= len(texts) * 0.5}
    parts, used = [], set()
    for i, (u, t) in enumerate(texts.items()):
        lines = [x for x in t.splitlines() if (i == 0 or x not in repeated) and x not in used]
        if i:
            used.update(x for x in lines if len(x) < 120)
        else:
            used.update(lines)
        if lines:
            parts.append(f"=== PAGE {urlparse(u).path or '/'} ===\n" + "\n".join(lines))
    return "\n\n".join(parts)[:SITE_TEXT], list(pages)


ASK = """Below is the text of every page of the website of "{name}", a {business} (each page starts with "=== PAGE"). Read all of it and answer with ONE JSON object and nothing else:

{{
  "address": "street address or empty",
  "phone": "main phone or empty",
  "hours": {{"0": [["09:00","18:00"]], ...}},   // Monday = "0" ... Sunday = "6", 24-hour times; omit closed days; {{}} if the site does not say
  "people": ["names of {resources} that take bookings, if listed"],
  "items": [{{"title": "...", "price": 0, "price_note": "", "category": "", "minutes": 0, "details": {{}}}}],   // the {items} offered, at most 60
  "knowledge": "everything a customer could ask that the pages answer: what the business does and for whom, each service in a line, location, areas served, parking, payment, insurance, policies, delivery, offers, guarantees, the team, how to book, common questions with their answers. Plain sentences, one per line."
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
    r = client.messages.create(model=settings().chat_model, max_tokens=12000, messages=[{"role": "user", "content": prompt}])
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
    items = [i for i in (data.get("items") or []) if isinstance(i, dict) and str(i.get("title") or "").strip()][:60]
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
    text, pages = read_site(url)
    if len(text) < 200:
        raise ValueError("The website has too little text to read (it may need a browser to show its content).")
    done = apply(db, company, extract(company, text, client))
    if not (done["items"] or done["knowledge"] or done["hours"]):
        raise ValueError("The website was read but nothing about the business was found on it.")
    return {**done, "pages": len(pages)}
