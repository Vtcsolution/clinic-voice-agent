"""Settings, read from the environment (and from .env when it is there)."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _get(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


@dataclass(frozen=True)
class Settings:
    retell_api_key: str
    retell_public_key: str
    retell_agent_id: str
    retell_llm_id: str
    retell_voice_id: str
    retell_model: str
    public_base_url: str
    dashboard_password: str
    clinic_name: str
    clinic_phone: str
    clinic_address: str
    clinic_timezone: str
    agent_name: str
    db_path: str


def settings() -> Settings:
    """Read fresh each time, so tests and the setup script see changes."""
    return Settings(
        retell_api_key=_get("RETELL_API_KEY"),
        retell_public_key=_get("RETELL_PUBLIC_KEY"),
        retell_agent_id=_get("RETELL_AGENT_ID"),
        retell_llm_id=_get("RETELL_LLM_ID"),
        retell_voice_id=_get("RETELL_VOICE_ID"),
        retell_model=_get("RETELL_MODEL", "gpt-4.1"),
        public_base_url=_get("PUBLIC_BASE_URL").rstrip("/"),
        dashboard_password=_get("DASHBOARD_PASSWORD"),
        clinic_name=_get("CLINIC_NAME", "Maple Dental"),
        clinic_phone=_get("CLINIC_PHONE", "(555) 010-0199"),
        clinic_address=_get("CLINIC_ADDRESS", "120 Main Street, Suite 4"),
        clinic_timezone=_get("CLINIC_TIMEZONE", "America/New_York"),
        agent_name=_get("AGENT_NAME", "Ava"),
        db_path=_get("DB_PATH", str(ROOT / "data" / "clinic.db")),
    )
