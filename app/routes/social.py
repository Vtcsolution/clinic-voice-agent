"""The Social media page: write (or let the AI write), pick platforms and a time, see what went out and how it did."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import social
from ..deps import Me, db_session, member, no_cross_site, owner
from ..models import Company, Media, SocialPost

router = APIRouter(dependencies=[Depends(no_cross_site)])
files = APIRouter()


class PostIn(BaseModel):
    text: str = Field("", max_length=5000)
    link: str = Field("", max_length=400)
    platforms: list[str] = []
    media_id: int | None = None
    when: str = "best"          # now | at | best | draft
    at: str = ""                # "2026-12-28T10:00" in the business's own time


class ApproveIn(BaseModel):
    at: str = ""


class WriteIn(BaseModel):
    topic: str = Field("", max_length=600)
    count: int = 3
    platforms: list[str] = []
    emoji: bool = False


class MediaIn(BaseModel):
    data: str = Field(..., max_length=6_000_000)
    name: str = Field("", max_length=120)


def _post(db: Session, me: Me, post_id: int) -> SocialPost:
    p = db.get(SocialPost, post_id)
    if p is None or p.company_id != me.company.id:
        raise HTTPException(status_code=404, detail="That post was not found.")
    return p


def _media(db: Session, c: Company, media_id: int | None) -> int | None:
    if not media_id:
        return None
    m = db.get(Media, media_id)
    if m is None or m.company_id != c.id:
        raise HTTPException(status_code=404, detail="That picture was not found.")
    return m.id


def _platforms(c: Company, picked: list[str]) -> list[str]:
    ready = social.ready_platforms(c)
    out = [p for p in social.PLATFORMS if p in picked]
    if not out:
        raise HTTPException(status_code=422, detail="Tick at least one platform.")
    missing = [social.PLATFORMS[p] for p in out if p not in ready]
    if missing:
        raise HTTPException(status_code=409, detail=f"Connect {', '.join(missing)} first (Integrations).")
    return out


def _when(db: Session, c: Company, body_when: str, at: str) -> tuple[str, datetime | None]:
    if body_when == "draft":
        return "draft", None
    if body_when == "now":
        return "scheduled", datetime.now(timezone.utc)
    if body_when == "at":
        try:
            t = social.local_to_utc(c, at)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if t < datetime.now(timezone.utc) - timedelta(minutes=5):
            raise HTTPException(status_code=422, detail="That time has passed. Pick a time ahead.")
        return "scheduled", t
    slots = social.next_slots(db, c, 1)
    return "scheduled", slots[0] if slots else datetime.now(timezone.utc) + timedelta(days=1)


@router.get("/api/social")
def overview(me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    c = me.company
    posts = list(db.scalars(select(SocialPost).where(SocialPost.company_id == c.id).order_by(SocialPost.id.desc()).limit(300)))
    pictures = {m.id: m for m in db.scalars(select(Media).where(Media.company_id == c.id).order_by(Media.id.desc()).limit(200))}
    on = social.connected(c)
    since = datetime.now(timezone.utc) - timedelta(days=30)
    month = [p for p in posts if p.posted_at and social.aware(p.posted_at) >= since]
    tot = social.totals({str(p.id): social.totals(p.stats) for p in month})
    return {
        "posts": [social.post_out(p, pictures.get(p.media_id)) for p in posts],
        "platforms": [{"key": k, "name": n, "on": on[k], "ready": k in social.ready_platforms(c)} for k, n in social.PLATFORMS.items()],
        "auto": social.auto(c), "media": [social.media_out(m) for m in pictures.values()], "demo": c.is_demo,
        "next_best": [s.isoformat() for s in social.next_slots(db, c, 3)],
        "month": {"posted": len(month), **tot, "waiting": sum(1 for p in posts if p.status == "draft"),
                  "coming": sum(1 for p in posts if p.status == "scheduled"), "failed": sum(1 for p in posts if p.status in ("failed", "partly"))},
    }


@router.post("/api/social/posts")
def add_post(body: PostIn, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    c = db.get(Company, me.company.id)
    if not body.text.strip() and not body.media_id:
        raise HTTPException(status_code=422, detail="Write something or add a picture.")
    p = SocialPost(company_id=c.id, text=body.text.strip(), link=body.link.strip(), platforms=_platforms(c, body.platforms),
                   media_id=_media(db, c, body.media_id), made_by="team")
    p.status, p.post_at = _when(db, c, body.when, body.at)
    db.add(p)
    db.flush()
    if body.when == "now":
        social.publish(db, c, p)
    return {"ok": True, "post": social.post_out(p, db.get(Media, p.media_id) if p.media_id else None)}


@router.put("/api/social/posts/{post_id}")
def edit_post(post_id: int, body: PostIn, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    c = db.get(Company, me.company.id)
    p = _post(db, me, post_id)
    if p.status == "posted":
        raise HTTPException(status_code=409, detail="This post is already out. Change it on the platform itself.")
    p.text, p.link = body.text.strip(), body.link.strip()
    p.platforms, p.media_id = _platforms(c, body.platforms), _media(db, c, body.media_id)
    if p.status == "partly":      # what went out stays; the rest is tried again
        p.results = {k: v for k, v in (p.results or {}).items() if (v or {}).get("ok")}
    else:
        p.results = {}
    p.tries = 0
    p.status, p.post_at = _when(db, c, body.when, body.at)
    if body.when == "now":
        social.publish(db, c, p)
    return {"ok": True, "post": social.post_out(p, db.get(Media, p.media_id) if p.media_id else None)}


@router.post("/api/social/posts/{post_id}/approve")
def approve(post_id: int, body: ApproveIn, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    c = db.get(Company, me.company.id)
    p = _post(db, me, post_id)
    if p.status != "draft":
        raise HTTPException(status_code=409, detail="This post is not waiting for an OK.")
    _platforms(c, p.platforms or [])
    if body.at:
        p.status, p.post_at = _when(db, c, "at", body.at)
    elif p.post_at and social.aware(p.post_at) > datetime.now(timezone.utc):
        p.status = "scheduled"
    else:
        p.status, p.post_at = _when(db, c, "best", "")
    return {"ok": True, "post": social.post_out(p)}


@router.post("/api/social/posts/{post_id}/now")
def post_now(post_id: int, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    c = db.get(Company, me.company.id)
    p = _post(db, me, post_id)
    if p.status == "posted":
        raise HTTPException(status_code=409, detail="This post is already out.")
    _platforms(c, p.platforms or [])
    if p.status != "partly":
        p.results = {}
    p.tries = 0
    out = social.publish(db, c, p)
    return {"ok": True, **out, "post": social.post_out(p)}


@router.post("/api/social/posts/{post_id}/copy")
def copy_post(post_id: int, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    p = _post(db, me, post_id)
    n = SocialPost(company_id=p.company_id, text=p.text, link=p.link, platforms=list(p.platforms or []), media_id=p.media_id, status="draft", made_by="team")
    db.add(n)
    db.flush()
    return {"ok": True, "post": social.post_out(n)}


@router.delete("/api/social/posts/{post_id}")
def delete_post(post_id: int, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    db.delete(_post(db, me, post_id))
    return {"ok": True}


@router.post("/api/social/write")
def write(body: WriteIn, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    """The AI writes posts; each becomes a draft on the next free good time, waiting for the OK."""
    c = db.get(Company, me.company.id)
    plats = _platforms(c, body.platforms)
    count = max(1, min(7, body.count))
    if c.is_demo:
        texts = [f"{t} #{c.city.replace(' ', '')}" for t in _demo_texts(c, body.topic, count)]
    else:
        try:
            texts = social.write(c, body.topic, count, plats, body.emoji, db)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=502, detail=f"The AI could not write the posts: {str(exc)[:160]}") from exc
    if not texts:
        raise HTTPException(status_code=502, detail="The AI gave no posts. Try again with a clearer topic.")
    slots = social.next_slots(db, c, len(texts))
    made = []
    for i, text in enumerate(texts):
        p = SocialPost(company_id=c.id, text=text[:5000], platforms=plats, status="draft", made_by="ai",
                       post_at=slots[i] if i < len(slots) else None)
        db.add(p)
        made.append(p)
    db.flush()
    return {"ok": True, "posts": [social.post_out(p) for p in made]}


def _demo_texts(c: Company, topic: str, count: int) -> list[str]:
    about = topic.strip() or "what we do"
    base = [f"At {c.name} we love helping with {about}. Send us a message and we answer in a minute, day or night.",
            f"Thinking about {about}? Book a time with {c.name} this week. Message us and we find a slot that suits you.",
            f"A quick tip on {about} from the {c.name} team: ask early, plan ahead, and we take care of the rest.",
            f"New this month at {c.name}: more times to book for {about}. Write to us to hear more.",
            f"Thank you for choosing {c.name}. Questions about {about}? We are one message away.",
            f"Weekend plans? {c.name} is open for {about}. Message us to book.",
            f"Your questions about {about}, answered fast. That is the {c.name} promise."]
    return base[:count]


@router.post("/api/social/media")
def upload(body: MediaIn, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    try:
        m = social.save_media(db, me.company, body.data, body.name)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"ok": True, "media": social.media_out(m)}


@router.delete("/api/social/media/{media_id}")
def remove_media(media_id: int, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    m = db.get(Media, media_id)
    if m is None or m.company_id != me.company.id:
        raise HTTPException(status_code=404, detail="That picture was not found.")
    waiting = db.scalar(select(SocialPost.id).where(SocialPost.media_id == m.id, SocialPost.status.in_(("draft", "scheduled"))))
    if waiting:
        raise HTTPException(status_code=409, detail="A post that has not gone out yet uses this picture. Change that post first.")
    db.delete(m)
    return {"ok": True}


@router.put("/api/social/auto")
def save_auto(body: dict, me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    c = db.get(Company, me.company.id)
    cfg = social.clean_auto(body or {}, c)
    if cfg["on"]:
        _platforms(c, cfg["platforms"])
    return {"ok": True, "auto": cfg}


@router.post("/api/social/quick")
def quick(me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    """The one-click start: autopilot on with good settings and the first week written."""
    c = db.get(Company, me.company.id)
    try:
        return {"ok": True, **social.quick_start(db, c)}
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@files.get("/media/{name}")
def media_file(name: str, db: Session = Depends(db_session)) -> Response:
    """Public on purpose: Facebook and Instagram fetch the picture by its link. The token is long and random."""
    token = name.rsplit(".", 1)[0]
    m = db.scalar(select(Media).where(Media.token == token)) if token else None
    if m is None:
        raise HTTPException(status_code=404, detail="Not found.")
    return Response(content=m.data, media_type=m.mime, headers={"Cache-Control": "public, max-age=86400"})
