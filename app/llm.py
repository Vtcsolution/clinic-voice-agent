"""A business's own AI key: it picks the provider and the model (lowest cost or best quality), tests the key,
and its chat, WhatsApp, Messenger and Instagram answers then run on its own account, with no reply limit
from the plan. Without its own key, the platform's AI answers, within the plan's limit.

Claude runs on its own API; every other provider through the OpenAI-style chat API, tools included.
"""

from __future__ import annotations

import json
import time

import httpx

from .models import Company
from .security import decrypt

# key: name, kind, base address, the lowest-cost model, the best model, where to get a key
PROVIDERS: dict[str, dict] = {
    "anthropic": {"name": "Claude (Anthropic)", "kind": "anthropic", "base": "", "cheap": "claude-haiku-5-5", "best": "claude-opus-5-5",
                  "where": "console.anthropic.com, API keys"},
    "openai": {"name": "OpenAI (GPT)", "kind": "openai", "base": "https://api.openai.com/v1", "cheap": "gpt-4.1-mini", "best": "gpt-4.1",
               "where": "platform.openai.com, API keys"},
    "gemini": {"name": "Google Gemini", "kind": "openai", "base": "https://generativelanguage.googleapis.com/v1beta/openai", "cheap": "gemini-2.5-flash",
               "best": "gemini-2.5-pro", "where": "aistudio.google.com, Get API key"},
    "groq": {"name": "Groq (very fast)", "kind": "openai", "base": "https://api.groq.com/openai/v1", "cheap": "llama-3.1-8b-instant",
             "best": "llama-3.3-70b-versatile", "where": "console.groq.com, API keys"},
    "deepseek": {"name": "DeepSeek", "kind": "openai", "base": "https://api.deepseek.com/v1", "cheap": "deepseek-chat", "best": "deepseek-chat",
                 "where": "platform.deepseek.com, API keys"},
    "mistral": {"name": "Mistral", "kind": "openai", "base": "https://api.mistral.ai/v1", "cheap": "mistral-small-latest", "best": "mistral-large-latest",
                "where": "console.mistral.ai, API keys"},
    "openrouter": {"name": "OpenRouter (hundreds of models, one key)", "kind": "openai", "base": "https://openrouter.ai/api/v1",
                   "cheap": "openai/gpt-4.1-mini", "best": "openai/gpt-4.1", "where": "openrouter.ai, Keys"},
}
TIERS = ("cheap", "best", "custom")


def model_of(provider: str, tier: str, custom: str = "") -> str:
    p = PROVIDERS[provider]
    return (custom.strip() if tier == "custom" and custom.strip() else p["best" if tier == "best" else "cheap"])[:120]


def own(company: Company) -> dict | None:
    """The business's own provider, key and model, or None (the platform's AI answers)."""
    ai = company.ai or {}
    if not company.ai_key or ai.get("provider") not in PROVIDERS or not ai.get("on", True):
        return None
    try:
        key = decrypt(company.ai_key)
    except Exception:  # noqa: BLE001  a key that cannot be read is no key
        return None
    p = PROVIDERS[ai["provider"]]
    return {"provider": ai["provider"], "kind": p["kind"], "base": p["base"], "key": key,
            "model": model_of(ai["provider"], ai.get("tier", "cheap"), ai.get("model", ""))}


def test(provider: str, key: str, model: str) -> dict:
    """One tiny question with the key: does it answer, how fast, and what went wrong if not."""
    p = PROVIDERS[provider]
    t0 = time.monotonic()
    try:
        if p["kind"] == "anthropic":
            import anthropic

            r = anthropic.Anthropic(api_key=key, max_retries=0, timeout=30).messages.create(
                model=model, max_tokens=10, messages=[{"role": "user", "content": "Reply with the word OK."}])
            said = "".join(b.text for b in r.content if b.type == "text")
        else:
            out = _post(p["base"], key, {"model": model, "max_tokens": 10, "messages": [{"role": "user", "content": "Reply with the word OK."}]}, 30)
            said = (out["choices"][0]["message"].get("content") or "").strip()
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "why": _plain(str(exc))}
    return {"ok": True, "ms": int((time.monotonic() - t0) * 1000), "said": said[:40], "model": model}


def _plain(why: str) -> str:
    low = why.lower()
    if "401" in low or "invalid" in low and "key" in low or "authentication" in low or "unauthorized" in low:
        return "The key was refused. Check that it is copied in full and still active."
    if "404" in low or "not found" in low or "does not exist" in low:
        return "That model is not available on this key. Pick another model."
    if "429" in low or "quota" in low or "rate" in low or "credit" in low or "billing" in low:
        return "The key works, but the account has no credit or hit its limit. Add credit with the provider."
    return f"It did not answer: {why[:160]}"


def _post(base: str, key: str, body: dict, timeout: int = 60) -> dict:
    r = httpx.post(f"{base}/chat/completions", headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                   json=body, timeout=timeout)
    if r.status_code >= 400:
        raise RuntimeError(f"{r.status_code} {r.text[:200]}")
    return r.json()


def openai_tools(tools: list[dict]) -> list[dict]:
    return [{"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["input_schema"]}} for t in tools]


def openai_turns(conf: dict, system: str, messages: list[dict], tools: list[dict], run_tool, steps: int) -> str:  # noqa: ANN001
    """The same agent loop as with Claude: the model may call tools; their results go back until it answers."""
    talk = [{"role": "system", "content": system}, *[{"role": m["role"], "content": m["content"]} for m in messages]]
    words = ""
    for _ in range(steps):
        out = _post(conf["base"], conf["key"], {"model": conf["model"], "max_tokens": 600, "messages": talk, "tools": openai_tools(tools)})
        msg = out["choices"][0]["message"]
        words = (msg.get("content") or "").strip() or words
        calls = msg.get("tool_calls") or []
        if not calls:
            break
        talk.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})
        for c in calls:
            try:
                args = json.loads(c["function"].get("arguments") or "{}")
            except ValueError:
                args = {}
            talk.append({"role": "tool", "tool_call_id": c["id"], "content": run_tool(c["function"]["name"], args if isinstance(args, dict) else {})})
        words = ""
    return words


def ask(company: Company, system: str, prompt: str, max_tokens: int = 800) -> str:
    """One question, one answer: on the business's own AI key when it has one, else the platform's model."""
    from .config import settings

    mine = own(company)
    if mine and mine["kind"] == "openai":
        out = _post(mine["base"], mine["key"], {"model": mine["model"], "max_tokens": max_tokens,
                                                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]})
        return (out["choices"][0]["message"].get("content") or "").strip()
    key = mine["key"] if mine else settings().anthropic_api_key
    if not key:
        raise RuntimeError("The AI is not set up yet. Add your own AI key on the AI models page.")
    import anthropic

    r = anthropic.Anthropic(api_key=key, max_retries=1, timeout=90).messages.create(
        model=mine["model"] if mine else settings().chat_model, max_tokens=max_tokens, system=system,
        messages=[{"role": "user", "content": prompt}])
    return "".join(b.text for b in r.content if b.type == "text").strip()
