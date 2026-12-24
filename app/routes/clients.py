"""Connect, updates and appearance for a business; the parent panel (clients, start a plan, renew, updates) for the platform."""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import clients, plans
from ..deps import Me, db_session, member, no_cross_site, owner, platform_admin
from ..models import Announcement, Company

router = APIRouter(dependencies=[Depends(no_cross_site)])


# ------------------------------------------------------------------ the business

@router.get("/api/connect")
def connect(me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    return clients.connect_state(db, me.company)


@router.post("/api/connect/check")
def connect_check(me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    c = db.get(Company, me.company.id)
    return clients.site_check(c)


@router.get("/api/connect/wordpress.zip")
def wordpress(me: Me = Depends(member)) -> Response:
    return Response(clients.wordpress_zip(me.company), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="ai-chat-plugin.zip"'})


@router.get("/api/updates")
def updates(me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    return {"updates": clients.updates_for(db, me.company)}


@router.post("/api/updates/{announcement_id}/seen")
def update_seen(announcement_id: int, me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    if db.get(Announcement, announcement_id) is None:
        raise HTTPException(status_code=404, detail="Not found.")
    clients.mark_seen(db, me.company, announcement_id)
    return {"ok": True}


@router.get("/api/appearance")
def get_appearance(me: Me = Depends(member)) -> dict:
    return {"theme": me.company.theme or {}, "icons": list(clients.ICON_NAMES), "pages": list(clients.PAGE_KEYS)}


@router.put("/api/appearance")
def put_appearance(body: dict, me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    c = db.get(Company, me.company.id)
    c.theme = clients.clean_theme(body or {})
    return {"ok": True, "theme": c.theme}


# ------------------------------------------------------------------ the platform: the parent panel

@router.get("/admin/clients")
def client_list(me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    out = clients.client_rows(db)
    out["plans"] = [{"key": k, "label": plans.PLANS[k]["label"], "price": plans.PLANS[k]["price"], "setup": plans.PLANS[k]["setup"]} for k in plans.PAID]
    return out


class StartIn(BaseModel):
    plan: str = Field(default="", max_length=20)
    days: int = Field(default=clients.MONTH_DAYS, ge=1, le=400)


def _company(db: Session, company_id: int) -> Company:
    c = db.get(Company, company_id)
    if c is None:
        raise HTTPException(status_code=404, detail="No such company.")
    return c


@router.post("/admin/clients/{company_id}/start")
def start(company_id: int, body: StartIn, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    """They paid: the demo becomes their workspace on the plan they chose (or the one given)."""
    c = _company(db, company_id)
    plan = body.plan or c.chosen_plan
    if plan not in plans.PAID:
        raise HTTPException(status_code=422, detail="Pick a plan.")
    return {"ok": True, **clients.go_live(db, c, plan, body.days)}


@router.post("/admin/clients/{company_id}/renew")
def renew(company_id: int, body: StartIn, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    """A month (or the days given) added to what is still paid, and a thank-you to the owner."""
    c = _company(db, company_id)
    if c.is_demo:
        raise HTTPException(status_code=409, detail="Start the plan first.")
    plan = body.plan or (c.plan if c.plan in plans.PAID else "")
    if plan not in plans.PAID:
        raise HTTPException(status_code=422, detail="Pick a plan.")
    out = clients.go_live(db, c, plan, body.days, extend=True)
    clients.renewed(db, c)
    return {"ok": True, **out}


@router.get("/admin/updates")
def update_list(me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    rows = db.scalars(select(Announcement).order_by(Announcement.id.desc()).limit(50))
    return {"updates": [{"id": a.id, "title": a.title, "body": a.body, "link": a.link, "plans": a.plans or [], "to_demos": a.to_demos,
                         "emailed": a.emailed, "at": a.created_at.isoformat() if a.created_at else None} for a in rows],
            "plans": [{"key": k, "label": plans.PLANS[k]["label"]} for k in (*plans.PAID, "trial")], "mail": clients.mail_ready()}


class UpdateIn(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    body: str = Field(min_length=3, max_length=3000)
    link: str = Field(default="", max_length=400)
    plans: list[str] = Field(default_factory=list, max_length=6)
    to_demos: bool = False
    email: bool = False


@router.post("/admin/updates")
def send_update(body: UpdateIn, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    link = body.link.strip()
    if link and not link.startswith(("https://", "http://")):
        raise HTTPException(status_code=422, detail="The link must start with https://")
    return {"ok": True, **clients.announce(db, body.title.strip(), body.body.strip(), link, body.plans, body.to_demos, body.email)}
