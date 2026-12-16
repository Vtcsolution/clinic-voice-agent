"""The Greatodeal website asks for a ready demo: a business said yes on the phone, so its own
workspace is made here, trained with what is known about it, with a login (email and password)
the website then emails to it. Only a caller that knows the shared key (PARTNER_KEY) is answered."""

import hmac
import secrets
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import demo, panels
from ..config import settings
from ..deps import db_session
from ..models import Company, User
from ..niches import NICHES
from ..security import hash_password

router = APIRouter(prefix="/api/partner")

# words in the kind of business -> the niche whose agents, pages and sample data fit it
NICHE_WORDS = [
    ("clinic", ("dental", "dentist", "clinic", "doctor", "medical", "physio", "chiropract", "veterin", "optic", "skin", "laser", "health")),
    ("salon", ("salon", "spa", "barber", "beauty", "nail", "hair", "lash", "massage")),
    ("real_estate", ("real estate", "estate agen", "property", "realt", "letting")),
    ("cars", ("car ", "cars", "auto", "vehicle", "dealer", "garage")),
    ("boats", ("boat", "yacht", "charter")),
    ("hotel", ("hotel", "resort", "guest house", "hostel", "bed and breakfast")),
    ("restaurant", ("restaurant", "cafe", "catering", "bakery", "bar ")),
    ("home", ("plumb", "electric", "clean", "roof", "hvac", "landscap", "handyman", "pest", "builder", "contractor", "removal", "locksmith")),
    ("fitness", ("gym", "fitness", "yoga", "pilates", "personal train")),
    ("education", ("school", "tutor", "academy", "nursery", "college", "training", "course")),
    ("travel", ("travel", "tour", "safari")),
]
# country -> money, dialling code (the niches default to the UAE)
PLACES = {
    "US": ("USD", "1"), "CA": ("CAD", "1"), "GB": ("GBP", "44"), "IE": ("EUR", "353"), "AU": ("AUD", "61"), "NZ": ("NZD", "64"),
    "AE": ("AED", "971"), "SA": ("SAR", "966"), "SG": ("SGD", "65"),
}
NAMES = {"united states": "US", "usa": "US", "canada": "CA", "united kingdom": "GB", "uk": "GB", "ireland": "IE", "australia": "AU",
         "new zealand": "NZ", "united arab emirates": "AE", "uae": "AE", "saudi arabia": "SA", "singapore": "SG"}


def niche_for(kind: str, wanted: str = "") -> str:
    if wanted in NICHES:
        return wanted
    words = f" {(kind or '').lower()} "
    return next((key for key, hints in NICHE_WORDS if any(h in words for h in hints)), "services")


def key_ok(x_partner_key: str = Header(default="")) -> None:
    want = settings().partner_key
    if not want:
        raise HTTPException(status_code=503, detail="The website connection is not set up: add its key on Connections.")
    if not hmac.compare_digest(want.encode(), (x_partner_key or "").encode()):
        raise HTTPException(status_code=401, detail="Wrong key.")


class DemoIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    email: str = Field(min_length=5, max_length=200)
    kind: str = Field(default="", max_length=120)       # "dental practices", "law firms"...
    niche: str = Field(default="", max_length=40)
    city: str = Field(default="", max_length=80)
    country: str = Field(default="", max_length=60)     # a two-letter code or the name
    timezone: str = Field(default="", max_length=60)
    phone: str = Field(default="", max_length=40)
    website: str = Field(default="", max_length=300)
    contact_name: str = Field(default="", max_length=120)
    agent_name: str = Field(default="Sara", max_length=60)
    brief: str = Field(default="", max_length=6000)
    panels: list[str] = Field(default_factory=list, max_length=10)


def _zone(name: str) -> str:
    try:
        ZoneInfo(name)
        return name
    except Exception:  # noqa: BLE001  an unknown zone: the niche's own stays
        return ""


@router.get("/ping", dependencies=[Depends(key_ok)])
def ping() -> dict:
    return {"ok": True, "brand": settings().brand}


@router.post("/demo", dependencies=[Depends(key_ok)])
def make_demo(body: DemoIn, db: Session = Depends(db_session)) -> dict:
    """Makes the demo workspace (or finds the one this email already has) and gives a fresh password and one-click link."""
    email = body.email.strip().lower()
    if "@" not in email:
        raise HTTPException(status_code=422, detail="That is not an email address.")
    user = db.scalar(select(User).where(User.email == email))
    company = db.get(Company, user.company_id) if user and user.company_id else None
    if user is not None and (company is None or not company.is_demo):
        raise HTTPException(status_code=409, detail="That email already has a real account.")
    password = secrets.token_urlsafe(9)
    read = None
    made = company is None
    if company is None:
        company = demo.create_company(db, name=body.name, niche_key=niche_for(body.kind, body.niche), city=body.city or "", phone=body.phone,
                                      email=email, website=body.website, agent_name=body.agent_name, is_demo=True, prospect_email=email)
        code = NAMES.get(body.country.strip().lower(), body.country.strip().upper())
        if code in PLACES:
            company.currency, company.country_code = PLACES[code]
        if _zone(body.timezone.strip()):
            company.timezone = body.timezone.strip()
        if body.city.strip():
            company.city = body.city.strip()
        demo.seed(db, company)
        if body.website.strip():
            from .. import site_import

            try:
                with db.begin_nested():
                    read = site_import.read_into(db, company, body.website.strip())
            except Exception as exc:  # noqa: BLE001  the demo is still made, with sample data
                read = {"error": str(exc)[:200]}
        user = demo.add_user(db, company, email, body.contact_name or "Owner", "owner", hash_password(password))
    else:
        user.password_hash, user.active = hash_password(password), True
    if body.brief.strip():
        company.brief = body.brief.strip()
    company.panels = panels.clean(body.panels)
    token = demo.magic_link(db, user, "demo", days=demo.DEMO_DAYS)
    base = settings().public_base_url
    return {"ok": True, "id": company.id, "made": made, "niche": company.niche, "link": f"{base}/go/{token}", "login": f"{base}/login",
            "page": f"{base}/c/{company.slug}", "email": email, "password": password, "days": demo.DEMO_DAYS, "site": read}
