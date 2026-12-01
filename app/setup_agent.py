"""Create (or update) the receptionist on the voice platform.

    python -m app.setup_agent            make or update her, and save the ids into .env
    python -m app.setup_agent --dry-run  only print what would be sent

Run it again after any change to agent_spec.py, the clinic details or PUBLIC_BASE_URL.
"""

import json
import re
import sys

from . import agent_spec
from .config import ROOT, Settings, settings
from .retell import Platform


def llm_body(s: Settings) -> dict:
    return {
        "model_config": {"type": "cascading", "primary": {"model": s.retell_model}, "temperature": 0},
        "start_speaker": "agent",
        "begin_message": agent_spec.begin_message(s),
        "general_prompt": agent_spec.prompt(s),
        "general_tools": agent_spec.tools(s),
    }


def agent_body(s: Settings, llm_id: str, voice_id: str) -> dict:
    return {
        "agent_name": f"{s.clinic_name} receptionist ({s.agent_name})",
        "response_engine": {"type": "retell-llm", "llm_id": llm_id},
        "voice_id": voice_id,
        "language": "en-US",
        "timezone": s.clinic_timezone,
        "webhook_url": f"{s.public_base_url}/webhooks/retell",
        "webhook_events": ["call_started", "call_ended", "call_analyzed"],
        "post_call_analysis_data": agent_spec.ANALYSIS,
        "end_call_after_silence_ms": 30000,
        "max_call_duration_ms": 10 * 60 * 1000,  # a demo call can never run up a bill
    }


def pick_voice(voices: list[dict]) -> str:
    """A female American English voice, the platform's own first (they need no extra account)."""
    def score(v: dict) -> int:
        return (
            (4 if (v.get("gender") or "").lower() == "female" else 0)
            + (2 if "american" in (v.get("accent") or "").lower() else 0)
            + (1 if (v.get("provider") or "").lower() == "retell" else 0)
        )
    if not voices:
        raise RuntimeError("The platform returned no voices. Set RETELL_VOICE_ID in .env by hand.")
    return max(voices, key=score)["voice_id"]


def remember(values: dict[str, str]) -> None:
    """Write the ids into .env, replacing the line if it is there."""
    path = ROOT / ".env"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    for key, value in values.items():
        line = f"{key}={value}"
        text, n = re.subn(rf"(?m)^{key}=.*$", line, text)
        if not n:
            text = text.rstrip("\n") + ("\n" if text else "") + line + "\n"
    path.write_text(text, encoding="utf-8")


def main() -> int:
    s = settings()
    dry = "--dry-run" in sys.argv
    if dry:
        print(json.dumps({"llm": llm_body(s), "agent": agent_body(s, s.retell_llm_id or "<new>", s.retell_voice_id or "<picked>")}, indent=2))
        return 0
    if not s.retell_api_key:
        print("RETELL_API_KEY is empty in .env. Put the key in and run this again.")
        return 1
    if not s.public_base_url.startswith("https://") or "example.com" in s.public_base_url:
        print("PUBLIC_BASE_URL in .env must be the real https address of this app. The platform calls it during a call.")
        return 1
    api = Platform(s.retell_api_key)
    voice = s.retell_voice_id or pick_voice(api.voices())
    llm = api.save_llm(s.retell_llm_id, llm_body(s))
    agent = api.save_agent(s.retell_agent_id, agent_body(s, llm["llm_id"], voice))
    remember({"RETELL_LLM_ID": llm["llm_id"], "RETELL_AGENT_ID": agent["agent_id"], "RETELL_VOICE_ID": voice})
    print(f"Done. Agent {agent['agent_id']} with voice {voice}. The ids are saved in .env. Restart the app to use them.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
