"""Connect, updates and appearance for a business; the parent panel (clients, start a plan, renew, updates) for the platform."""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import billing, clients, integrations, llm, plans
from ..security import encrypt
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


# ------------------------------------------------------------------ their own AI key and model

def _ai_view(c: Company) -> dict:
    ai = c.ai or {}
    mine = llm.own(c)
    return {"on": bool(mine), "provider": ai.get("provider", ""), "tier": ai.get("tier", "cheap"), "model": ai.get("model", ""),
            "using": mine["model"] if mine else "", "has_key": bool(c.ai_key), "last_test": ai.get("last_test"),
            "providers": [{"key": k, "name": p["name"], "cheap": p["cheap"], "best": p["best"], "where": p["where"]} for k, p in llm.PROVIDERS.items()]}


@router.get("/api/ai")
def get_ai(me: Me = Depends(member)) -> dict:
    return _ai_view(me.company)


class AiIn(BaseModel):
    provider: str = Field(max_length=20)
    tier: str = Field(default="cheap", max_length=10)
    model: str = Field(default="", max_length=120)
    key: str = Field(default="", max_length=400)      # empty: keep the saved key


def _ai_conf(c: Company, body: AiIn) -> tuple[str, str]:
    if body.provider not in llm.PROVIDERS or body.tier not in llm.TIERS:
        raise HTTPException(status_code=422, detail="Pick a provider and a model.")
    key = body.key.strip()
    if not key:
        same = (c.ai or {}).get("provider") == body.provider and c.ai_key
        if not same:
            raise HTTPException(status_code=422, detail="Paste the API key.")
        from ..security import decrypt

        key = decrypt(c.ai_key)
    return key, llm.model_of(body.provider, body.tier, body.model)


@router.post("/api/ai/test")
def test_ai(body: AiIn, me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    """Ask the model one tiny question with this key. Nothing is saved."""
    c = db.get(Company, me.company.id)
    key, model = _ai_conf(c, body)
    return llm.test(body.provider, key, model)


@router.put("/api/ai")
def save_ai(body: AiIn, me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    """Saved only after a test answered: a wrong key would leave their customers without answers."""
    c = db.get(Company, me.company.id)
    key, model = _ai_conf(c, body)
    result = llm.test(body.provider, key, model)
    if not result["ok"]:
        raise HTTPException(status_code=422, detail=result["why"])
    from datetime import datetime, timezone

    c.ai_key = encrypt(key)
    c.ai = {"provider": body.provider, "tier": body.tier, "model": body.model.strip()[:120] if body.tier == "custom" else "", "on": True,
            "last_test": {"ok": True, "ms": result["ms"], "at": datetime.now(timezone.utc).isoformat()}}
    return {"ok": True, **_ai_view(c)}


@router.delete("/api/ai")
def remove_ai(me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    c = db.get(Company, me.company.id)
    c.ai, c.ai_key = {}, ""
    return {"ok": True, **_ai_view(c)}


# ------------------------------------------------------------------ integrations: every connection, each with a Test button

def _kind(kind: str) -> str:
    if kind not in integrations.KINDS or kind == "ai":
        raise HTTPException(status_code=404, detail="Unknown connection.")
    return kind


@router.get("/api/integrations")
def integration_list(me: Me = Depends(member)) -> dict:
    return {"items": integrations.state(me.company), "email_to": me.user.email if "@" in me.user.email else ""}


@router.post("/api/integrations/{kind}/test")
def integration_test(kind: str, body: dict, me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    """Try it with what was typed (an empty secret means the saved one). Nothing is saved."""
    c = db.get(Company, me.company.id)
    result = integrations.run_test(c, _kind(kind), body or {}, me.user.email)
    secrets = ("token", "password", "x_key", "x_secret", "x_token", "x_token_secret", "li_token", "tg_token")
    if not any(str((body or {}).get(k) or "").strip() for k in secrets):
        integrations.note(c, kind, result)    # a test of what is saved is kept as its last test
    return result


@router.put("/api/integrations/{kind}")
def integration_save(kind: str, body: dict, me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    """Tested first; saved only if the test passed."""
    c = db.get(Company, me.company.id)
    result = integrations.run_test(c, _kind(kind), {**(body or {}), "send_test": False})
    if not result["ok"]:
        raise HTTPException(status_code=422, detail=result["why"])
    try:
        integrations.save(db, c, kind, body or {}, result)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    integrations.note(c, kind, result)
    return {"ok": True, "why": result["why"], "items": integrations.state(c)}


@router.delete("/api/integrations/{kind}")
def integration_remove(kind: str, me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    c = db.get(Company, me.company.id)
    integrations.remove(c, _kind(kind))
    return {"ok": True, "items": integrations.state(c)}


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


# ------------------------------------------------------------------ paying: PayPal by itself, Payoneer and bank with one OK

@router.get("/api/pay")
def pay_state(me: Me = Depends(member), db: Session = Depends(db_session)) -> dict:
    return billing.state(me.company)


class PayIn(BaseModel):
    plan: str = Field(max_length=20)
    method: str = Field(default="", max_length=20)
    reference: str = Field(default="", max_length=120)


def _plan(plan: str) -> str:
    if plan not in plans.PAID:
        raise HTTPException(status_code=422, detail="Pick a plan.")
    return plan


@router.post("/api/pay/paypal")
def pay_paypal(body: PayIn, me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    c = db.get(Company, me.company.id)
    try:
        return {"ok": True, "url": billing.paypal_start(db, c, _plan(body.plan))}
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/pay/paypal/return")
def paypal_back(token: str = "", db: Session = Depends(db_session)) -> RedirectResponse:
    """PayPal sends the payer back here. The order is read from PayPal itself; the browser is not trusted."""
    ok = False
    if token and len(token) < 60 and token.replace("-", "").isalnum():
        try:
            ok = billing.paypal_finish(db, token) is not None
        except RuntimeError:
            ok = False
    return RedirectResponse(f"/app#plan/{'paid' if ok else 'check'}", status_code=303)


@router.post("/api/pay/manual")
def pay_manual(body: PayIn, me: Me = Depends(owner), db: Session = Depends(db_session)) -> dict:
    if len(body.reference.strip()) < 3:
        raise HTTPException(status_code=422, detail="Type the payment reference or transfer number.")
    c = db.get(Company, me.company.id)
    try:
        return {"ok": True, **billing.claim(db, c, _plan(body.plan), body.method, body.reference)}
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


class DecideIn(BaseModel):
    received: bool


@router.post("/admin/clients/{company_id}/payment")
def payment_decision(company_id: int, body: DecideIn, me: Me = Depends(platform_admin), db: Session = Depends(db_session)) -> dict:
    c = _company(db, company_id)
    try:
        return {"ok": True, **billing.decide(db, c, body.received)}
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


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
