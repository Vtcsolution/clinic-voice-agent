"""The server.

    uvicorn app.main:app --port 8200
"""

import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from . import jobs, keys
from .config import settings
from .db import session
from .models import User
from .routes import admin, auth, clients, desk, hooks, partner, prospects, public, social
from .security import hash_password

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
WEB = Path(__file__).parent / "web"


def make_admin() -> None:
    """The platform admin from .env (ADMIN_EMAIL, ADMIN_PASSWORD), made on the first start."""
    s = settings()
    if not (s.admin_email and s.admin_password):
        return
    with session() as db:
        if db.scalar(select(User.id).where(User.email == s.admin_email)) is None:
            db.add(User(email=s.admin_email, name="Admin", role="super", password_hash=hash_password(s.admin_password)))


@asynccontextmanager
async def lifespan(_: FastAPI):
    make_admin()
    with session() as db:
        keys.load(db)
    task = asyncio.create_task(jobs.forever()) if settings().jobs_on else None
    yield
    if task:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="CRM", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


@app.middleware("http")
async def headers(request: Request, call_next):
    """The chat bubble runs on the businesses' own websites: only its endpoints may be called from there."""
    open_to_all = request.url.path.startswith(("/chat/", "/leads/", "/demo/start"))
    if open_to_all and request.method == "OPTIONS":
        response = Response(status_code=204)
    else:
        response = await call_next(request)
    if open_to_all:
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        response.headers["Access-Control-Max-Age"] = "86400"
    else:
        response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


for r in (public.router, auth.router, desk.router, admin.router, prospects.router, hooks.router, partner.router, clients.router, social.router, social.files):
    app.include_router(r)
app.mount("/static", StaticFiles(directory=WEB / "assets"), name="static")
