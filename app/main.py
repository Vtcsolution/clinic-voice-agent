"""The server: the demo page, the tools the agent calls during a call, the call
results the platform sends after it, and the clinic's dashboard.

    uvicorn app.main:app --port 8200
"""

import json
import secrets
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles

from . import booking
from .agent_spec import LEAD_CHOICES
from .config import settings
from .db import connect
from .retell import verified

WEB = Path(__file__).parent / "web"
app = FastAPI(title="Clinic voice receptionist", docs_url=None, redoc_url=None, openapi_url=None)
basic = HTTPBasic(realm="Clinic dashboard")


# ------------------------------------------------------------------ helpers

async def from_platform(request: Request) -> dict:
    """The JSON of a request, only if the voice platform signed it with our key."""
    raw = (await request.body()).decode("utf-8")
    if not verified(raw, settings().retell_api_key, request.headers.get("x-retell-signature")):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        return json.loads(raw or "{}")
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="Bad JSON") from exc


def staff(creds: HTTPBasicCredentials = Depends(basic)) -> None:
    password = settings().dashboard_password
    ok = bool(password) and creds.username == "clinic" and secrets.compare_digest(creds.password.encode(), password.encode())
    if not ok:
        raise HTTPException(status_code=401, detail="Wrong password", headers={"WWW-Authenticate": 'Basic realm="Clinic dashboard"'})


def _iso(ms) -> str | None:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat(timespec="seconds") if isinstance(ms, (int, float)) else None


# ------------------------------------------------------------------ pages

@app.get("/")
def home() -> FileResponse:
    return FileResponse(WEB / "index.html")


@app.get("/dashboard", dependencies=[Depends(staff)])
def dashboard() -> FileResponse:
    return FileResponse(WEB / "dashboard.html")


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.get("/api/config")
def config() -> dict:
    """What the demo page needs. Only values that are safe in a browser."""
    s = settings()
    return {
        "clinic": s.clinic_name,
        "agent": s.agent_name,
        "hours": booking.HOURS_SAID,
        "public_key": s.retell_public_key,
        "agent_id": s.retell_agent_id,
        "ready": bool(s.retell_public_key and s.retell_agent_id),
    }


# ------------------------------------------------------------------ tools the agent calls

TOOLS = {
    "check_availability": lambda a, call: booking.check_availability(str(a.get("day", "")), str(a.get("part_of_day", ""))),
    "book_appointment": lambda a, call: booking.book_appointment(
        str(a.get("patient_name", "")), str(a.get("phone", "")), str(a.get("day", "")), str(a.get("time", "")),
        str(a.get("reason", "")), a.get("new_patient") is True, call,
    ),
    "find_appointment": lambda a, call: booking.find_appointment(str(a.get("phone", ""))),
    "cancel_appointment": lambda a, call: booking.cancel_appointment(str(a.get("phone", "")), str(a.get("day", ""))),
    "reschedule_appointment": lambda a, call: booking.reschedule_appointment(
        str(a.get("phone", "")), str(a.get("new_day", "")), str(a.get("new_time", "")), call,
    ),
}


@app.post("/tools/{name}")
async def tool(name: str, request: Request) -> JSONResponse:
    body = await from_platform(request)
    run = TOOLS.get(name)
    if run is None:
        raise HTTPException(status_code=404, detail="No such tool")
    args = body.get("args") if isinstance(body.get("args"), dict) else {}
    call_id = (body.get("call") or {}).get("call_id") if isinstance(body.get("call"), dict) else None
    try:
        return JSONResponse(run(args, call_id))
    except Exception:  # noqa: BLE001 - the caller is on the line: give the agent words, not a stack trace
        return JSONResponse({"ok": False, "problem": "The calendar did not answer. Take the caller's name and number and say the team will call back."})


# ------------------------------------------------------------------ what the platform tells us about a call

@app.post("/webhooks/retell")
async def webhook(request: Request) -> Response:
    body = await from_platform(request)
    event, call = body.get("event"), body.get("call") or {}
    call_id = call.get("call_id")
    if not call_id or event not in {"call_started", "call_ended", "call_analyzed"}:
        return Response(status_code=204)
    start, end = call.get("start_timestamp"), call.get("end_timestamp")
    fields: dict = {"call_type": call.get("call_type"), "from_number": call.get("from_number"), "started_at": _iso(start)}
    if event in {"call_ended", "call_analyzed"}:
        fields |= {
            "ended_at": _iso(end),
            "duration_sec": round((end - start) / 1000) if isinstance(start, (int, float)) and isinstance(end, (int, float)) else None,
            "ended_because": call.get("disconnection_reason"),
            "transcript": call.get("transcript"),
            "recording_url": call.get("recording_url"),
        }
    if event == "call_analyzed":
        a = call.get("call_analysis") or {}
        mine = a.get("custom_analysis_data") or {}
        lead = str(mine.get("lead_status") or "").lower()
        fields |= {
            "summary": a.get("call_summary"),
            "sentiment": a.get("user_sentiment"),
            "lead_status": lead if lead in LEAD_CHOICES else None,
            "caller_name": mine.get("caller_name") or None,
            "call_reason": mine.get("call_reason") or None,
            "booked": int(bool(mine.get("appointment_booked"))) if "appointment_booked" in mine else None,
            "follow_up_note": mine.get("follow_up_note") or None,
        }
    fields = {k: v for k, v in fields.items() if v is not None}  # a later event never wipes what an earlier one stored
    with connect() as con:
        con.execute("INSERT OR IGNORE INTO calls (call_id) VALUES (?)", (call_id,))
        if fields:
            sets = ", ".join(f"{k} = ?" for k in fields)
            con.execute(f"UPDATE calls SET {sets}, updated_at = datetime('now') WHERE call_id = ?", (*fields.values(), call_id))
    return Response(status_code=204)


# ------------------------------------------------------------------ the dashboard's data

@app.get("/api/dashboard", dependencies=[Depends(staff)])
def dashboard_data() -> dict:
    today = booking.now().date().isoformat()
    with connect() as con:
        calls = [dict(r) for r in con.execute("SELECT * FROM calls ORDER BY COALESCE(started_at, updated_at) DESC LIMIT 100")]
        visits = [dict(r) for r in con.execute("SELECT * FROM appointments WHERE status = 'booked' AND day >= ? ORDER BY day, time LIMIT 200", (today,))]
    for v in visits:
        v["day_said"] = booking.day_said(booking.parse_day(v["day"]))
        v["time_said"] = booking.said(booking.parse_time(v["time"]))
    count = lambda status: sum(1 for c in calls if c["lead_status"] == status)  # noqa: E731
    return {
        "clinic": settings().clinic_name,
        "stats": {"calls": len(calls), "booked": sum(1 for c in calls if c["booked"]), "hot": count("hot"), "follow_up": count("follow_up"), "cold": count("cold")},
        "calls": calls,
        "appointments": visits,
    }


app.mount("/static", StaticFiles(directory=WEB / "assets"), name="static")
