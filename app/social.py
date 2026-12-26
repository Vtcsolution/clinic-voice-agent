"""Social media posting: one post goes to Facebook, Instagram, LinkedIn, X and Telegram, now or at a set time.
The AI writes posts from what the business sells, and the autopilot fills next week by itself, with or without
the owner's OK first. Posts that fail are tried again, then shown in the bell with the reason.

    facebook   the Facebook page already connected (page ID + page token)
    instagram  the Instagram business account on that page; needs a JPG picture
    x          the business's own X developer app: API key + secret, access token + secret (user context)
    linkedin   its own LinkedIn access token (w_member_social); a company page needs LinkedIn's page permission
    telegram   its own bot, added as an admin of its channel

What platforms do not allow, we do not fake: a demo never posts for real, and a failure says why.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import crm, schedule
from .config import settings
from .models import Company, Item, Media, SocialPost
from .security import decrypt, encrypt

log = logging.getLogger("social")

PLATFORMS = {
    "facebook": "Facebook",
    "instagram": "Instagram",
    "linkedin": "LinkedIn",
    "x": "X (Twitter)",
    "telegram": "Telegram",
}
X_API = "https://api.x.com/2"
LINKEDIN_API = "https://api.linkedin.com"
TELEGRAM_API = "https://api.telegram.org"
MAX_TRIES = 3
MAX_MEDIA = 4 * 1024 * 1024
MIME = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
STATUSES = ("draft", "scheduled", "posted", "partly", "failed")
X_LIMIT = 280
TELEGRAM_CAPTION = 1024

DEFAULT_AUTO = {"on": False, "per_week": 3, "days": [0, 2, 4], "time": "10:00", "platforms": [], "approve": True,
                "topics": "", "emoji": False, "images": True}


class Refused(Exception):
    """A failure that trying again will not fix (not connected, no picture for Instagram, too long for X)."""


def graph_base() -> str:
    return f"https://graph.facebook.com/{settings().wa_api_version}"


def linkedin_version() -> str:
    import os

    return os.environ.get("LINKEDIN_VERSION", "202510")


# ------------------------------------------------------------------ saved accounts and keys

def keys(c: Company) -> dict:
    """The secrets of X, LinkedIn and Telegram, kept as one encrypted JSON."""
    if not c.social_keys:
        return {}
    try:
        return json.loads(decrypt(c.social_keys))
    except Exception:  # noqa: BLE001  keys that cannot be read are no keys
        return {}


def set_keys(c: Company, values: dict) -> None:
    clean = {k: v for k, v in values.items() if v}
    c.social_keys = encrypt(json.dumps(clean)) if clean else ""


def accounts(c: Company) -> dict:
    return dict((c.social or {}).get("accounts") or {})


def set_account(c: Company, kind: str, info: dict | None) -> None:
    s = dict(c.social or {})
    acc = dict(s.get("accounts") or {})
    if info:
        acc[kind] = info
    else:
        acc.pop(kind, None)
    s["accounts"] = acc
    c.social = s


def connected(c: Company) -> dict[str, bool]:
    k = keys(c)
    return {
        "facebook": bool(c.fb_page_id and c.fb_page_token),
        "instagram": bool(c.ig_account_id and c.fb_page_token),
        "linkedin": bool(k.get("li_token") and accounts(c).get("linkedin", {}).get("author")),
        "x": all(k.get(n) for n in ("x_key", "x_secret", "x_token", "x_token_secret")),
        "telegram": bool(k.get("tg_token") and accounts(c).get("telegram", {}).get("chat")),
    }


def ready_platforms(c: Company) -> list[str]:
    """What a post can go to: every platform in a demo (nothing is really posted), else what is connected."""
    on = connected(c)
    return list(PLATFORMS) if c.is_demo else [p for p in PLATFORMS if on[p]]


def auto(c: Company) -> dict:
    return {**DEFAULT_AUTO, **((c.social or {}).get("auto") or {})}


def clean_auto(raw: dict, c: Company) -> dict:
    out = dict(DEFAULT_AUTO)
    out["on"] = bool(raw.get("on"))
    out["approve"] = bool(raw.get("approve", True))
    out["emoji"] = bool(raw.get("emoji"))
    out["images"] = bool(raw.get("images", True))
    try:
        out["per_week"] = max(1, min(21, int(raw.get("per_week") or 3)))
    except (TypeError, ValueError):
        out["per_week"] = 3
    days = sorted({int(d) for d in (raw.get("days") or []) if str(d).isdigit() and 0 <= int(d) <= 6})
    out["days"] = days or [0, 2, 4]
    t = schedule.parse_time(str(raw.get("time") or "10:00"))
    out["time"] = t.strftime("%H:%M") if t else "10:00"
    out["platforms"] = [p for p in PLATFORMS if p in (raw.get("platforms") or [])]
    out["topics"] = str(raw.get("topics") or "").strip()[:1500]
    s = dict(c.social or {})
    s["auto"] = out
    c.social = s
    return out


# ------------------------------------------------------------------ pictures

def save_media(db: Session, c: Company, data_url: str, name: str = "") -> Media:
    """A picture sent from the browser as a data URL. Kept here so Facebook and Instagram can fetch it by link."""
    m = re.match(r"^data:(image/[a-z]+);base64,(.+)$", (data_url or "").strip(), re.S)
    if not m or m.group(1) not in MIME:
        raise ValueError("Send a JPG, PNG or WEBP picture.")
    try:
        raw = base64.b64decode(m.group(2), validate=False)
    except ValueError as exc:
        raise ValueError("The picture could not be read.") from exc
    if len(raw) > MAX_MEDIA:
        raise ValueError("The picture is over 4 MB. Make it smaller and try again.")
    if not _looks_like(raw, m.group(1)):
        raise ValueError("That file is not the picture it says it is.")
    row = Media(company_id=c.id, token=secrets.token_urlsafe(18), mime=m.group(1), name=(name or "picture")[:120], data=raw, size=len(raw))
    db.add(row)
    db.flush()
    return row


def _looks_like(raw: bytes, mime: str) -> bool:
    if mime == "image/jpeg":
        return raw[:3] == b"\xff\xd8\xff"
    if mime == "image/png":
        return raw[:8] == b"\x89PNG\r\n\x1a\n"
    if mime == "image/webp":
        return raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"
    return False


def media_url(m: Media) -> str:
    return f"{settings().public_base_url}/media/{m.token}.{MIME.get(m.mime, 'jpg')}"


def media_out(m: Media) -> dict:
    return {"id": m.id, "url": media_url(m), "name": m.name, "mime": m.mime, "size": m.size, "used": m.used or 0}


# ------------------------------------------------------------------ the words of a post on each platform

def x_length(text: str) -> int:
    """X counts every link as 23 letters."""
    return len(re.sub(r"https?://\S+", "x" * 23, text))


def words_for(platform: str, p: SocialPost) -> str:
    text, link = (p.text or "").strip(), (p.link or "").strip()
    if link and platform in ("linkedin", "x", "telegram") and link not in text:
        text = f"{text}\n\n{link}"
    if link and platform == "facebook" and p.media_id and link not in text:
        text = f"{text}\n\n{link}"
    return text


def check(platform: str, p: SocialPost, media: Media | None) -> str:
    """The reason this post cannot go to this platform, or empty."""
    text = words_for(platform, p)
    if platform == "instagram":
        if not media:
            return "Instagram needs a picture."
        if media.mime != "image/jpeg":
            return "Instagram only takes JPG pictures."
    if platform == "x" and x_length(text) > X_LIMIT:
        return f"Too long for X: {x_length(text)} of {X_LIMIT} letters."
    if platform == "telegram" and media and len(text) > TELEGRAM_CAPTION:
        return f"Too long for a Telegram picture caption: {len(text)} of {TELEGRAM_CAPTION} letters."
    if not text and not media:
        return "The post is empty."
    return ""


# ------------------------------------------------------------------ sending, one function per platform: (id, link)

def _meta(method: str, path: str, token: str, data: dict | None = None, params: dict | None = None) -> dict:
    r = httpx.request(method, f"{graph_base()}/{path}", data=data, params=params, headers={"Authorization": f"Bearer {token}"}, timeout=40)
    try:
        body = r.json()
    except ValueError:
        body = {}
    if r.status_code >= 400:
        why = (body.get("error") or {}).get("message") or f"Meta answered {r.status_code}."
        if r.status_code in (400, 403) and any(w in why.lower() for w in ("permission", "expired", "invalid oauth", "does not exist")):
            raise Refused(f"Meta said: {why[:180]}")
        raise RuntimeError(f"Meta said: {why[:180]}")
    return body


def send_facebook(c: Company, p: SocialPost, media: Media | None) -> tuple[str, str]:
    token = decrypt(c.fb_page_token)
    text = words_for("facebook", p)
    if media:
        out = _meta("POST", f"{c.fb_page_id}/photos", token, data={"url": media_url(media), "caption": text})
        pid = out.get("post_id") or out.get("id", "")
    else:
        data = {"message": text}
        if p.link:
            data["link"] = p.link
        pid = _meta("POST", f"{c.fb_page_id}/feed", token, data=data).get("id", "")
    return pid, f"https://www.facebook.com/{pid}" if pid else ""


def send_instagram(c: Company, p: SocialPost, media: Media | None) -> tuple[str, str]:
    token = decrypt(c.fb_page_token)
    box = _meta("POST", f"{c.ig_account_id}/media", token, data={"image_url": media_url(media), "caption": words_for("instagram", p)})["id"]
    for _ in range(10):        # a picture is usually ready at once; wait a little when it is not
        state = _meta("GET", box, token, params={"fields": "status_code"}).get("status_code", "FINISHED")
        if state == "FINISHED":
            break
        if state == "ERROR":
            raise Refused("Instagram could not read the picture. Use a JPG under 8 MB, at least 320 pixels wide.")
        time.sleep(2)
    mid = _meta("POST", f"{c.ig_account_id}/media_publish", token, data={"creation_id": box})["id"]
    try:
        link = _meta("GET", mid, token, params={"fields": "permalink"}).get("permalink", "")
    except Exception:  # noqa: BLE001  the post is up; the link is only nice to have
        link = ""
    return mid, link


def _enc(s: str) -> str:
    return quote(str(s), safe="~-._")


def oauth1_header(method: str, url: str, k: dict, params: dict | None = None) -> str:
    """OAuth 1.0a for X: the request is signed with the app's keys and the account's access token."""
    oauth = {"oauth_consumer_key": k["x_key"], "oauth_nonce": secrets.token_hex(16), "oauth_signature_method": "HMAC-SHA1",
             "oauth_timestamp": str(int(time.time())), "oauth_token": k["x_token"], "oauth_version": "1.0"}
    pairs = sorted((_enc(a), _enc(b)) for a, b in {**oauth, **(params or {})}.items())
    base = "&".join([method.upper(), _enc(url), _enc("&".join(f"{a}={b}" for a, b in pairs))])
    key = f"{_enc(k['x_secret'])}&{_enc(k['x_token_secret'])}"
    oauth["oauth_signature"] = base64.b64encode(hmac.new(key.encode(), base.encode(), hashlib.sha1).digest()).decode()
    return "OAuth " + ", ".join(f'{_enc(a)}="{_enc(b)}"' for a, b in sorted(oauth.items()))


def _x_error(r: httpx.Response) -> str:
    try:
        d = r.json()
    except ValueError:
        return f"X answered {r.status_code}."
    return str(d.get("detail") or d.get("title") or (d.get("errors") or [{}])[0].get("message") or f"X answered {r.status_code}.")[:180]


def send_x(c: Company, p: SocialPost, media: Media | None) -> tuple[str, str]:
    k = keys(c)
    body: dict = {"text": words_for("x", p)}
    if media:
        url = f"{X_API}/media/upload"
        up = httpx.post(url, headers={"Authorization": oauth1_header("POST", url, k)}, timeout=60,
                        files={"media": (f"picture.{MIME.get(media.mime, 'jpg')}", media.data, media.mime)}, data={"media_category": "tweet_image"})
        if up.status_code >= 400:
            raise RuntimeError(f"X did not take the picture: {_x_error(up)}")
        mid = (up.json().get("data") or {}).get("id") or up.json().get("media_id_string")
        if mid:
            body["media"] = {"media_ids": [str(mid)]}
    url = f"{X_API}/tweets"
    r = httpx.post(url, headers={"Authorization": oauth1_header("POST", url, k)}, json=body, timeout=40)
    if r.status_code in (401, 403):
        raise Refused(f"X refused the post: {_x_error(r)}. Check the app has Read and Write access, then make new access tokens.")
    if r.status_code >= 400:
        raise RuntimeError(f"X said: {_x_error(r)}")
    tid = (r.json().get("data") or {}).get("id", "")
    return tid, f"https://x.com/i/web/status/{tid}" if tid else ""


def _li_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}", "LinkedIn-Version": linkedin_version(), "X-Restli-Protocol-Version": "2.0.0"}


def send_linkedin(c: Company, p: SocialPost, media: Media | None) -> tuple[str, str]:
    token, author = keys(c)["li_token"], accounts(c)["linkedin"]["author"]
    body: dict = {"author": author, "commentary": words_for("linkedin", p), "visibility": "PUBLIC",
                  "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
                  "lifecycleState": "PUBLISHED", "isReshareDisabledByAuthor": False}
    if media:
        init = httpx.post(f"{LINKEDIN_API}/rest/images?action=initializeUpload", headers=_li_headers(token),
                          json={"initializeUploadRequest": {"owner": author}}, timeout=30)
        if init.status_code >= 400:
            raise RuntimeError(f"LinkedIn did not take the picture: {init.text[:160]}")
        v = init.json()["value"]
        put = httpx.put(v["uploadUrl"], content=media.data, headers={"Authorization": f"Bearer {token}"}, timeout=60)
        if put.status_code >= 400:
            raise RuntimeError(f"LinkedIn did not take the picture: {put.status_code}")
        body["content"] = {"media": {"id": v["image"]}}
    r = httpx.post(f"{LINKEDIN_API}/rest/posts", headers=_li_headers(token), json=body, timeout=40)
    if r.status_code in (401, 403):
        raise Refused(f"LinkedIn refused the post ({r.status_code}). The token may have expired (they last 60 days) or lacks the posting permission.")
    if r.status_code >= 400:
        raise RuntimeError(f"LinkedIn said: {r.text[:180]}")
    urn = r.headers.get("x-restli-id", "")
    return urn, f"https://www.linkedin.com/feed/update/{urn}" if urn else ""


def send_telegram(c: Company, p: SocialPost, media: Media | None) -> tuple[str, str]:
    token, chat = keys(c)["tg_token"], accounts(c)["telegram"]["chat"]
    text = words_for("telegram", p)
    if media:
        r = httpx.post(f"{TELEGRAM_API}/bot{token}/sendPhoto", data={"chat_id": chat, "caption": text},
                       files={"photo": (f"picture.{MIME.get(media.mime, 'jpg')}", media.data, media.mime)}, timeout=60)
    else:
        r = httpx.post(f"{TELEGRAM_API}/bot{token}/sendMessage", json={"chat_id": chat, "text": text}, timeout=30)
    d = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if not d.get("ok"):
        why = d.get("description") or f"Telegram answered {r.status_code}."
        if r.status_code in (400, 401, 403):
            raise Refused(f"Telegram said: {why[:160]}")
        raise RuntimeError(f"Telegram said: {why[:160]}")
    mid = str(d["result"]["message_id"])
    name = accounts(c)["telegram"].get("username", "")
    return mid, f"https://t.me/{name}/{mid}" if name else ""


SENDERS = {"facebook": send_facebook, "instagram": send_instagram, "linkedin": send_linkedin, "x": send_x, "telegram": send_telegram}


# ------------------------------------------------------------------ publishing

def publish(db: Session, c: Company, p: SocialPost, now: datetime | None = None) -> dict:
    """Send the post to each platform that does not have it yet. Failures that may pass are tried again later."""
    now = now or datetime.now(timezone.utc)
    media = db.get(Media, p.media_id) if p.media_id else None
    results, on, retry = dict(p.results or {}), connected(c), False
    for plat in p.platforms or []:
        if (results.get(plat) or {}).get("ok"):
            continue
        at = now.isoformat()
        why = check(plat, p, media)
        if not why and not c.is_demo and not on.get(plat):
            why = f"{PLATFORMS.get(plat, plat)} is not connected (Integrations)."
        if why:
            results[plat] = {"ok": False, "why": why, "at": at, "final": True}
            continue
        if c.is_demo:
            results[plat] = {"ok": True, "demo": True, "why": "Demo: shown as posted, nothing was really sent.", "at": at, "id": "", "url": ""}
            continue
        try:
            pid, url = SENDERS[plat](c, p, media)
            results[plat] = {"ok": True, "id": str(pid), "url": url, "at": at}
        except Refused as exc:
            results[plat] = {"ok": False, "why": str(exc)[:240], "at": at, "final": True}
        except Exception as exc:  # noqa: BLE001  the network or the platform had a bad moment
            log.warning("posting to %s for company %s failed: %s", plat, c.id, exc)
            results[plat] = {"ok": False, "why": str(exc)[:240] or exc.__class__.__name__, "at": at}
            retry = True
    p.results = results
    p.tries = (p.tries or 0) + 1
    good = [k for k in p.platforms or [] if (results.get(k) or {}).get("ok")]
    bad = [k for k in p.platforms or [] if not (results.get(k) or {}).get("ok")]
    if media and good:
        media.used = (media.used or 0) + 1
    if bad and retry and p.tries < MAX_TRIES:
        p.status, p.post_at = "scheduled", now + timedelta(minutes=15 * p.tries)
        return {"status": p.status, "results": results}
    p.status = "posted" if not bad else ("partly" if good else "failed")
    p.posted_at = now if good else p.posted_at
    names = lambda ks: ", ".join(PLATFORMS.get(k, k) for k in ks)  # noqa: E731
    first = (p.text or "").strip().replace("\n", " ")[:70]
    if good:
        crm.log(db, c.id, None, "social", f"Posted on {names(good)}: {first}")
    if bad:
        reasons = "; ".join(f"{PLATFORMS.get(k, k)}: {results[k]['why']}" for k in bad)
        crm.log(db, c.id, None, "social", f"A post did not go out on {names(bad)}. {reasons}"[:900])
    return {"status": p.status, "results": results}


def publish_due(db: Session, now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    rows = list(db.scalars(select(SocialPost).where(SocialPost.status == "scheduled", SocialPost.post_at <= now).order_by(SocialPost.post_at).limit(25)))
    done = 0
    for p in rows:
        c = db.get(Company, p.company_id)
        if c is None or not c.active:
            continue
        try:
            publish(db, c, p, now)
            done += 1
        except Exception:  # noqa: BLE001  one broken post never stops the others
            log.exception("post %s could not be published", p.id)
            p.status, p.results = "failed", {**(p.results or {}), "error": {"ok": False, "why": "Something broke while posting."}}
    return done


# ------------------------------------------------------------------ likes and comments (Facebook and Instagram)

def refresh_stats(db: Session, days: int = 14) -> int:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = list(db.scalars(select(SocialPost).where(SocialPost.status.in_(("posted", "partly")), SocialPost.posted_at >= since).limit(200)))
    seen = 0
    for p in rows:
        c = db.get(Company, p.company_id)
        if c is None or c.is_demo or not c.fb_page_token:
            continue
        token, stats = decrypt(c.fb_page_token), dict(p.stats or {})
        for plat, fields in (("facebook", "likes.summary(true).limit(0),comments.summary(true).limit(0),shares"),
                             ("instagram", "like_count,comments_count")):
            r = (p.results or {}).get(plat) or {}
            if not r.get("ok") or not r.get("id"):
                continue
            try:
                d = _meta("GET", r["id"], token, params={"fields": fields})
            except Exception:  # noqa: BLE001  numbers can wait for the next round
                continue
            if plat == "facebook":
                stats[plat] = {"likes": (d.get("likes") or {}).get("summary", {}).get("total_count", 0),
                               "comments": (d.get("comments") or {}).get("summary", {}).get("total_count", 0),
                               "shares": (d.get("shares") or {}).get("count", 0)}
            else:
                stats[plat] = {"likes": d.get("like_count", 0), "comments": d.get("comments_count", 0), "shares": 0}
            seen += 1
        p.stats = stats
    return seen


def totals(stats: dict | None) -> dict:
    out = {"likes": 0, "comments": 0, "shares": 0}
    for v in (stats or {}).values():
        for k in out:
            out[k] += int((v or {}).get(k) or 0)
    return out


# ------------------------------------------------------------------ when: the next good times

def local_to_utc(c: Company, value: str) -> datetime:
    """'2026-12-28T10:00' typed in the business's own time."""
    try:
        naive = datetime.fromisoformat(value.strip()[:16])
    except ValueError as exc:
        raise ValueError("Pick a day and a time.") from exc
    return naive.replace(tzinfo=schedule.now(c).tzinfo).astimezone(timezone.utc)


def next_slots(db: Session, c: Company, count: int, cfg: dict | None = None, now: datetime | None = None) -> list[datetime]:
    """The next free posting times: on the chosen days at the chosen time, one post a day, up to six weeks ahead."""
    cfg = cfg or auto(c)
    clock = (now.astimezone(schedule.now(c).tzinfo) if now else schedule.now(c))
    t = schedule.parse_time(cfg.get("time") or "10:00") or schedule.parse_time("10:00")
    taken = {
        (aware(p).astimezone(clock.tzinfo)).date()
        for p in db.scalars(select(SocialPost.post_at).where(SocialPost.company_id == c.id, SocialPost.status.in_(("draft", "scheduled")),
                                                            SocialPost.post_at.is_not(None)))
    }
    out, day = [], clock.date()
    for _ in range(42):
        at = datetime.combine(day, t, clock.tzinfo)
        if day.weekday() in (cfg.get("days") or [0, 2, 4]) and at > clock + timedelta(minutes=10) and day not in taken:
            out.append(at.astimezone(timezone.utc))
            taken.add(day)
            if len(out) >= count:
                break
        day += timedelta(days=1)
    return out


def aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# ------------------------------------------------------------------ the AI writer

def write(c: Company, topic: str, count: int, platforms: list[str], emoji: bool = False, db: Session | None = None) -> list[str]:
    """Ready post texts, from what the business really sells and says. Nothing invented."""
    from . import llm
    from .niches import niche

    count = max(1, min(7, int(count or 1)))
    items = []
    if db is not None:
        items = [f"- {i.title}" + (f" ({c.currency} {i.price}{' ' + i.price_note if i.price_note else ''})" if i.price else "")
                 for i in db.scalars(select(Item).where(Item.company_id == c.id, Item.active.is_(True)).limit(15))]
    short = "x" in platforms
    system = (
        "You write social media posts for a small business. Write like its own team: warm, clear, short sentences, plain words. "
        "Use only the facts given. Never invent prices, offers, discounts, awards, reviews, numbers or opening hours. "
        "Each post has one idea and ends with one simple call to action (message us, book, visit the website, call). "
        + ("You may use at most one emoji. " if emoji else "Do not use emoji. ")
        + "Add two or three fitting hashtags at the end. "
        + (f"Each post must be under 240 characters, hashtags included, because it also goes to X. " if short else "Each post is 40 to 120 words. ")
        + 'Answer with JSON only: {"posts": ["first post", "second post"]}'
    )
    facts = "\n".join(x for x in [
        f"Business: {c.name} ({niche(c.niche).label}) in {c.city}.",
        f"Website: {c.website}" if c.website else "",
        f"Phone: {c.phone}" if c.phone else "",
        f"About: {(c.brief or '')[:1500]}" if c.brief else "",
        f"Facts: {(c.knowledge or '')[:1500]}" if c.knowledge else "",
        "What it offers:\n" + "\n".join(items) if items else "",
    ] if x)
    ask = f"{facts}\n\nWrite {count} different posts" + (f" about: {topic.strip()[:600]}" if topic.strip() else
                                                         ", each about a different thing it offers or a useful tip for its customers") + "."
    said = llm.ask(c, system, ask, max_tokens=300 + 260 * count)
    return parse_posts(said)[:count]


def parse_posts(said: str) -> list[str]:
    said = (said or "").strip()
    try:
        start, end = said.index("{"), said.rindex("}") + 1
        posts = json.loads(said[start:end]).get("posts") or []
        out = [str(x).strip() for x in posts if str(x).strip()]
        if out:
            return out
    except (ValueError, AttributeError):
        pass
    return [part.strip() for part in re.split(r"\n\s*\n", said) if len(part.strip()) > 20]


# ------------------------------------------------------------------ the autopilot

def run_autopilot(db: Session, now: datetime | None = None, writer=None) -> int:  # noqa: ANN001
    """Once a day per business: if next week has fewer posts than it asked for, the AI writes the rest."""
    now = now or datetime.now(timezone.utc)
    made = 0
    for c in list(db.scalars(select(Company).where(Company.active.is_(True), Company.is_demo.is_(False), Company.social.is_not(None)))):
        if not auto(c)["on"]:
            continue
        clock = now.astimezone(schedule.now(c).tzinfo)
        today = clock.date().isoformat()
        if (c.social or {}).get("auto_day") == today or clock.hour < 6:
            continue
        s = dict(c.social or {})
        s["auto_day"] = today
        c.social = s
        made += fill_week(db, c, now, writer)[0]
    return made


def fill_week(db: Session, c: Company, now: datetime | None = None, writer=None) -> tuple[int, str]:  # noqa: ANN001
    """Write the posts the coming week still needs. (how many, the reason when none)."""
    now = now or datetime.now(timezone.utc)
    writer = writer or write
    cfg = auto(c)
    plats = [p for p in cfg["platforms"] if p in ready_platforms(c)]
    if not plats:
        return 0, "No connected platform is ticked."
    week = now + timedelta(days=7)
    planned = db.scalar(select(func.count()).select_from(SocialPost).where(
        SocialPost.company_id == c.id, SocialPost.status.in_(("draft", "scheduled")), SocialPost.post_at <= week)) or 0
    need = cfg["per_week"] - planned
    if need <= 0:
        return 0, "The coming week already has its posts."
    slots = [t for t in next_slots(db, c, need, cfg, now) if t <= week + timedelta(days=1)]
    if not slots:
        return 0, "No free day in the coming week."
    try:
        texts = writer(c, cfg["topics"], len(slots), plats, cfg["emoji"], db)
    except Exception as exc:  # noqa: BLE001
        why = f"The autopilot could not write next week's posts: {str(exc)[:160]}"
        crm.log(db, c.id, None, "social", why)
        return 0, why
    pictures = list(db.scalars(select(Media).where(Media.company_id == c.id).order_by(Media.used, Media.id))) if cfg["images"] else []
    made = 0
    for i, (text, at) in enumerate(zip(texts, slots)):
        pic = pictures[i % len(pictures)] if pictures else None
        db.add(SocialPost(company_id=c.id, text=text[:5000], platforms=plats, media_id=pic.id if pic else None,
                          status="draft" if cfg["approve"] else "scheduled", post_at=at, made_by="ai"))
        made += 1
    if made:
        crm.log(db, c.id, None, "social", f"The AI wrote {made} posts for the coming days"
                + (". They wait for your OK on Social media." if cfg["approve"] else " and they go out by themselves."))
    return made, ""


def quick_start(db: Session, c: Company, writer=None) -> dict:  # noqa: ANN001
    """One click: the autopilot on with good settings (3 a week, Mon Wed Fri 10:00, your OK first, every connected
    platform), and the first week written at once."""
    plats = [p for p in ready_platforms(c) if p != "instagram" or db.scalar(select(Media.id).where(Media.company_id == c.id))]
    if not plats:
        raise ValueError("Connect Facebook, Instagram, LinkedIn, X or Telegram first (Integrations).")
    old = auto(c)
    cfg = clean_auto({**old, "on": True, "approve": True, "platforms": plats,
                      "per_week": old["per_week"] or 3, "days": old["days"] or [0, 2, 4], "time": old["time"] or "10:00"}, c)
    if c.is_demo:
        return {"auto": cfg, "made": 0, "why": "Demo: the autopilot is shown on; it writes once the plan is live."}
    made, why = fill_week(db, c, None, writer)
    return {"auto": cfg, "made": made, "why": why}


# ------------------------------------------------------------------ the tests for Integrations

def test_x(k: dict) -> dict:
    if not all(k.get(n) for n in ("x_key", "x_secret", "x_token", "x_token_secret")):
        return {"ok": False, "why": "Type all four: API key, API key secret, access token and access token secret."}
    url = f"{X_API}/users/me"
    try:
        r = httpx.get(url, headers={"Authorization": oauth1_header("GET", url, k)}, timeout=20)
    except httpx.HTTPError as exc:
        return {"ok": False, "why": f"X did not answer: {exc.__class__.__name__}"}
    if r.status_code >= 400:
        return {"ok": False, "why": f"X refused the keys: {_x_error(r)}"}
    user = (r.json().get("data") or {}).get("username", "")
    return {"ok": True, "why": f"Connected: @{user}. Posts go out on this account.", "username": user}


def test_linkedin(token: str, org: str) -> dict:
    if not token:
        return {"ok": False, "why": "Paste the LinkedIn access token."}
    try:
        r = httpx.get(f"{LINKEDIN_API}/v2/userinfo", headers={"Authorization": f"Bearer {token}"}, timeout=20)
    except httpx.HTTPError as exc:
        return {"ok": False, "why": f"LinkedIn did not answer: {exc.__class__.__name__}"}
    if r.status_code >= 400:
        return {"ok": False, "why": "LinkedIn refused the token. Make a new one with the openid, profile and w_member_social permissions."}
    me = r.json()
    org = "".join(ch for ch in org if ch.isdigit())
    if org:
        return {"ok": True, "why": f"Token works ({me.get('name', '')}). Posts go to company page {org}; the token needs LinkedIn's page permission.",
                "author": f"urn:li:organization:{org}", "name": me.get("name", "")}
    return {"ok": True, "why": f"Connected: {me.get('name', 'your profile')}. Posts go on this profile. Tokens last 60 days.",
            "author": f"urn:li:person:{me.get('sub', '')}", "name": me.get("name", "")}


def test_telegram(token: str, chat: str) -> dict:
    chat = chat.strip()
    if not token or not chat:
        return {"ok": False, "why": "Type the bot token and the channel (@name or its ID)."}
    if not chat.startswith("@") and not chat.lstrip("-").isdigit():
        chat = "@" + chat.lstrip("@")
    try:
        me = httpx.get(f"{TELEGRAM_API}/bot{token}/getMe", timeout=20).json()
        if not me.get("ok"):
            return {"ok": False, "why": "Telegram refused the bot token. Copy it again from BotFather."}
        ch = httpx.get(f"{TELEGRAM_API}/bot{token}/getChat", params={"chat_id": chat}, timeout=20).json()
        if not ch.get("ok"):
            return {"ok": False, "why": f"The bot cannot see {chat}. Add the bot to the channel as an admin."}
        mem = httpx.get(f"{TELEGRAM_API}/bot{token}/getChatMember", params={"chat_id": chat, "user_id": me["result"]["id"]}, timeout=20).json()
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        return {"ok": False, "why": f"Telegram did not answer: {exc.__class__.__name__}"}
    status = ((mem.get("result") or {}).get("status")) or ""
    if status not in ("administrator", "creator"):
        return {"ok": False, "why": "The bot is in the channel but is not an admin. Make it an admin with the right to post."}
    r = ch["result"]
    return {"ok": True, "why": f"Connected: {r.get('title', chat)}. The bot can post there.", "chat": str(r.get("id", chat)),
            "username": r.get("username", ""), "title": r.get("title", "")}


# ------------------------------------------------------------------ the demo

def seed_demo(db: Session, c: Company) -> None:
    """A demo opens with a week of posts already: two posted with numbers, one coming, one waiting for the OK."""
    from .niches import niche

    n = niche(c.niche)
    offers = [i["title"] for i in n.sample_items[:4]] or ["our service"]
    now = datetime.now(timezone.utc)
    texts = [
        f"New week at {c.name}. {offers[0]} is open for bookings, and our AI assistant answers you day and night. Send us a message to book. #{c.city.replace(' ', '')} #{re.sub(r'[^A-Za-z]', '', n.label)}",
        f"Questions about {offers[min(1, len(offers) - 1)].lower()}? Ask us on WhatsApp and get an answer in a minute, any time. #{c.city.replace(' ', '')} #SmallBusiness",
        f"Planning ahead? Book {offers[min(2, len(offers) - 1)].lower()} with {c.name} this week. Message us and we find a time that suits you. #{c.city.replace(' ', '')}",
        f"Thank you to everyone who visited us this month. Tell us what you would like to see next. #{c.city.replace(' ', '')} #ThankYou",
    ]
    plats = ["facebook", "instagram", "linkedin"]
    demo_result = {k: {"ok": True, "demo": True, "why": "Demo: shown as posted, nothing was really sent.", "at": now.isoformat()} for k in plats}
    db.add(SocialPost(company_id=c.id, text=texts[0], platforms=plats, status="posted", post_at=now - timedelta(days=3), posted_at=now - timedelta(days=3),
                      results=demo_result, stats={"facebook": {"likes": 34, "comments": 5, "shares": 3}, "instagram": {"likes": 61, "comments": 8, "shares": 0}},
                      made_by="ai", tries=1))
    db.add(SocialPost(company_id=c.id, text=texts[1], platforms=plats, status="posted", post_at=now - timedelta(days=1), posted_at=now - timedelta(days=1),
                      results=demo_result, stats={"facebook": {"likes": 18, "comments": 2, "shares": 1}, "instagram": {"likes": 40, "comments": 3, "shares": 0}},
                      made_by="ai", tries=1))
    later = ["facebook", "linkedin"]   # Instagram needs a picture; the demo has none yet
    db.add(SocialPost(company_id=c.id, text=texts[2], platforms=later, status="scheduled", post_at=now + timedelta(days=1, hours=2), made_by="ai"))
    db.add(SocialPost(company_id=c.id, text=texts[3], platforms=later, status="draft", post_at=now + timedelta(days=3), made_by="ai"))
    s = dict(c.social or {})
    s["auto"] = {**DEFAULT_AUTO, "on": True, "platforms": plats}
    c.social = s


def post_out(p: SocialPost, media: Media | None = None) -> dict:
    return {"id": p.id, "text": p.text, "link": p.link, "platforms": p.platforms or [], "status": p.status,
            "post_at": p.post_at.isoformat() if p.post_at else None, "posted_at": p.posted_at.isoformat() if p.posted_at else None,
            "results": {k: {kk: vv for kk, vv in (v or {}).items() if kk != "final"} for k, v in (p.results or {}).items()},
            "stats": totals(p.stats), "made_by": p.made_by, "media": media_out(media) if media else None, "tries": p.tries or 0}

