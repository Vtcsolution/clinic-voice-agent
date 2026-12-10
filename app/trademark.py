"""The free brand name check: is a name close to a trademark that is already live?

A first look, never a legal opinion. It asks a trademark records service (Marker API: US
records, a free account covers 1,000 checks a month) for live marks that contain the name,
and sorts them: the same name, a close name, or nothing close.

The account's username and password are typed on the Connections page (kept encrypted) or
set in .env as MARKER_API_USERNAME and MARKER_API_PASSWORD.
"""

import logging
import os
import re
from difflib import SequenceMatcher
from urllib.parse import quote

import httpx
from sqlalchemy.orm import Session

from .models import Setting
from .security import decrypt, encrypt

log = logging.getLogger("trademark")
URL = "https://markerapi.com/api/v2/trademarks/trademark/{term}/status/active/start/1/username/{user}/password/{password}"
WORDS = {
    "high": "This name, or one almost the same, is already a live trademark. Using it could bring a legal letter and a forced rename.",
    "medium": "There are live trademarks close to this name. Whether they block you depends on what you sell: this needs a proper look.",
    "low": "We found no live US trademark with this name. That is a good first sign, not a clearance: similar-sounding names and "
           "Canadian records are not covered by this quick check.",
    "unknown": "We could not run the check just now. We saved your request and will send you the result.",
}


class CheckError(Exception):
    pass


def _stored(db: Session, key: str) -> str:
    row = db.get(Setting, key)
    return decrypt(row.value) if row and row.value else ""


def account(db: Session) -> tuple[str, str]:
    return (_stored(db, "key:marker_user") or os.getenv("MARKER_API_USERNAME", "").strip(),
            _stored(db, "key:marker_pass") or os.getenv("MARKER_API_PASSWORD", "").strip())


def set_account(db: Session, username: str, password: str) -> None:
    for key, value in (("key:marker_user", username), ("key:marker_pass", password)):
        row = db.get(Setting, key)
        if row:
            row.value = encrypt(value.strip())
        else:
            db.add(Setting(key=key, value=encrypt(value.strip())))


def ready(db: Session) -> bool:
    return all(account(db))


def _get(url: str) -> dict:
    try:
        r = httpx.get(url, timeout=25)
    except httpx.HTTPError as exc:
        raise CheckError("The trademark records did not answer.") from exc
    if r.status_code >= 400:
        raise CheckError(f"The trademark records said {r.status_code}.")
    try:
        data = r.json()
    except ValueError as exc:
        raise CheckError("The trademark records sent something unreadable.") from exc
    return data if isinstance(data, dict) else {}


def plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


def closeness(name: str, mark: str) -> int:
    """2 = the same name, 1 = close, 0 = not close."""
    a, b = plain(name), plain(mark)
    if not a or not b:
        return 0
    if a == b or a.removesuffix("s") == b.removesuffix("s"):
        return 2
    if len(a) >= 4 and (b.startswith(a) or b.endswith(a) or a.startswith(b) and len(b) >= 4):
        return 1
    return 1 if SequenceMatcher(None, a, b).ratio() >= 0.82 else 0


def check(db: Session, name: str) -> dict:
    """{"risk": high|medium|low|unknown, "words", "matches": [{mark, owner, status, description, serial, same}], "total"}."""
    name = re.sub(r"\s+", " ", (name or "").strip())[:80]
    user, password = account(db)
    if not (user and password):
        return {"risk": "unknown", "words": WORDS["unknown"], "matches": [], "total": 0, "name": name}
    try:
        data = _get(URL.format(term=quote(name, safe=""), user=quote(user, safe=""), password=quote(password, safe="")))
    except CheckError as exc:
        log.warning("name check failed: %s", exc)
        return {"risk": "unknown", "words": WORDS["unknown"], "matches": [], "total": 0, "name": name}
    found = []
    for t in data.get("trademarks") or []:
        mark = str(t.get("wordmark") or "").strip()
        score = closeness(name, mark)
        if score:
            found.append({"mark": mark, "owner": str(t.get("owner") or "")[:120], "status": str(t.get("status") or t.get("statusdescription") or "Live")[:60],
                          "description": str(t.get("description") or "")[:200], "serial": str(t.get("serialnumber") or "")[:20], "same": score == 2})
    found.sort(key=lambda m: not m["same"])
    risk = "high" if any(m["same"] for m in found) else "medium" if found else "low"
    return {"risk": risk, "words": WORDS[risk], "matches": found[:8], "total": len(found), "name": name}


def result_html(business: str, r: dict, page: str) -> str:
    """The result as an email."""
    head = {"high": "High risk", "medium": "Needs a closer look", "low": "No direct match found", "unknown": "We are checking"}[r["risk"]]
    rows = "".join(f"<li>{_esc(m['mark'])}, owned by {_esc(m['owner'] or 'not stated')}</li>" for m in r["matches"][:5])
    p = "font:15px/1.6 Arial,sans-serif;color:#12262b;margin:0 0 14px"
    return (f'<p style="{p}">Your free name check for <b>{_esc(r["name"])}</b>: <b>{head}</b>.</p><p style="{p}">{_esc(r["words"])}</p>'
            + (f'<ul style="{p}">{rows}</ul>' if rows else "")
            + f'<p style="{p}">Talk to us about it, free: <a href="{page}">{page}</a></p>'
            + f'<p style="font:12px/1.5 Arial,sans-serif;color:#7d9096">{_esc(business)}. This is a first look at US records, not a legal opinion.</p>')


def _esc(text: str) -> str:
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
