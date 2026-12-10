"""Who is asking: the login cookie, the company they work for, and small guards."""

import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .db import session
from .models import Company, LoginSession, User
from .security import aware, token_id

COOKIE = "sid"
AS_COMPANY = "as_company"   # a platform admin looking at one company


def db_session():
    with session() as db:
        yield db


@dataclass
class Me:
    user: User
    company: Company | None

    @property
    def super(self) -> bool:
        return self.user.role == "super"

    @property
    def owner(self) -> bool:
        return self.user.role in {"owner", "super"}


def current(request: Request, db: Session = Depends(db_session)) -> Me:
    token = request.cookies.get(COOKIE)
    row = db.get(LoginSession, token_id(token)) if token else None
    if row is None or aware(row.expires_at) < datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="Please sign in.")
    user = db.get(User, row.user_id)
    if user is None or not user.active:
        raise HTTPException(status_code=401, detail="Please sign in.")
    company = db.get(Company, user.company_id) if user.company_id else None
    if user.role == "super":
        picked = request.cookies.get(AS_COMPANY, "")
        company = db.get(Company, int(picked)) if picked.isdigit() else None
    elif company is None or not company.active:
        raise HTTPException(status_code=403, detail="This account is switched off. Contact support.")
    return Me(user=user, company=company)


def member(me: Me = Depends(current)) -> Me:
    if me.company is None:
        raise HTTPException(status_code=409, detail="Open a company first.")
    return me


def owner(me: Me = Depends(member)) -> Me:
    if not me.owner:
        raise HTTPException(status_code=403, detail="Only the owner can do that.")
    return me


def platform_admin(me: Me = Depends(current)) -> Me:
    if not me.super:
        raise HTTPException(status_code=403, detail="Platform admins only.")
    return me


def no_cross_site(request: Request) -> None:
    """Changes come only from our own pages: a JSON body plus a same-site cookie stop forged forms."""
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        kind = request.headers.get("content-type", "")
        if not kind.startswith("application/json"):
            raise HTTPException(status_code=415, detail="Send JSON.")


class Limiter:
    """At most `count` hits per key in `seconds`. In memory: enough for one server."""

    def __init__(self, count: int, seconds: int):
        self.count, self.seconds = count, seconds
        self.hits: dict[str, deque] = defaultdict(deque)

    def ok(self, key: str) -> bool:
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > self.seconds:
            q.popleft()
        if len(q) >= self.count:
            return False
        q.append(now)
        if len(self.hits) > 50_000:
            self.hits.clear()
        return True


def client_ip(request: Request) -> str:
    """nginx on the same server sets X-Real-IP; anything else could be made up."""
    peer = request.client.host if request.client else ""
    if peer in {"127.0.0.1", "::1"}:
        return request.headers.get("x-real-ip") or peer
    return peer
