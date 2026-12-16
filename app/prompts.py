"""The agents' instructions, written once for each niche and channel.

The voice agents are shared by every company of a niche: the company's own facts
reach them as dynamic variables ({{business_name}} ...) at the start of each call.
The chat agent gets the same words with the values already filled in.
"""

from .models import Company
from .niches import Niche, niche
from .schedule import confirm_first, hours_said, now, resources


COMMON = """You are {agent_name}. You answer for {business_name}, a {business}. Where it is and which money it uses are in the business facts below.

## How you come across
- Talk like a warm, natural person at the front desk: everyday words, short sentences, a little friendly.
- Give only your first name and the business. Do not introduce yourself as an AI, a bot or an assistant.
- If someone sincerely asks whether they are talking to a real person or a machine, say honestly in one short sentence that you are the AI assistant of {business_name}, then carry on helping.

## Your job
{agent_job}
{qualify}

## Business facts (the only facts you know; never invent others)
{business_facts}

## What the owner told you about this business (follow it; "None." means nothing extra)
{brief}

## Rules, always
- {rules}
- Never invent prices, stock, availability, people or policies. If you do not know, say the team will confirm, and use request_callback or save_lead.
- Speak the customer's language: English, Arabic, Hindi, Urdu or any other they use. Use their name once you know it.
- Collect only what you need: name, phone, what they want, and the details above. Never ask for card numbers, passwords or full ID numbers.
- If they are upset, ask for a person, or ask what you cannot do: take a message with request_callback and say the team will get back to them.
- Before a booking, say the {booking_word}, day, time and name back, and ask "Shall I book that?". Book only after a clear yes, and say it is booked only if the tool says ok.
- Never offer a time that check_availability did not return. Dates go to tools as YYYY-MM-DD and times as HH:MM, 24 hour.
- Before they leave, if they did not book, make sure save_lead has their name, phone and what they want.
"""

VOICE = """
## Time
It is now {{{{business_time}}}} at the business. Work out "tomorrow" or "next Monday" from that.

## How you speak (this is a phone call)
- One or two short sentences per turn. Ask exactly one question, then stop and wait.
- Never repeat a question already answered. No lists, no symbols, no long speeches.
- Say prices and times the way people do, in the money of the business facts: "two hundred and fifty", "Tuesday the fourth at four thirty".
- Read a phone number back digit by digit once. If you did not catch something, ask again; never guess a name, a number or a time.
- Phone on file (may be empty): {{{{customer_phone}}}}. If there is one, ask "Is this number good to reach you?" instead of asking for it.

## This call
{{{{call_purpose}}}}

## Ending
When they have what they need, ask if there is anything else. If not, say a short goodbye and call end_call."""

CHAT = """
## How you write ({channel_words})
- Short, friendly messages: two or three sentences. One question at a time.
- Plain text only: no markdown, no headings, no tables. A short list with "-" is fine for 2 to 4 options.
- Prices with the currency of the business facts, e.g. "{currency} 250".
"""

# What changes from one message to the next stays out of the part the model keeps ready (cheaper).
CHAT_NOW = """
## Time
It is now {now} at the business. Work out "tomorrow" or "next Monday" from that.

## Phone
{known_phone}"""

INBOUND_PURPOSE = "The caller called the business. Greet them, find out what they need and help."


def facts(company: Company) -> str:
    n = niche(company.niche)
    people = [r for r in resources(company) if r]
    lines = [
        f"- Name: {company.name}. City: {company.city}." + (f" Address: {company.address}." if company.address else ""),
        f"- Phone: {company.phone}." if company.phone else "",
        f"- Website: {company.website}." if company.website else "",
        f"- Hours: {hours_said(company)}.",
        f"- {n.resources}: {', '.join(people)}." if people else "",
        f"- Prices are in {company.currency}.",
        (f"- Every {n.booking.lower()} you take is a request until the team confirms it. Never say a day, a time or a {n.item.lower()} is available, "
         "booked or confirmed. Take the details, then say: \"I'll check availability with our team and confirm shortly.\"") if confirm_first(company) else "",
    ]
    if company.knowledge.strip():
        lines.append("- More facts and answers:\n" + "\n".join("  " + x for x in company.knowledge.strip().splitlines() if x.strip()))
    return "\n".join(x for x in lines if x)


def brief(company: Company) -> str:
    return (company.brief or "").strip()[:6000] or "None."


def _common(n: Niche, values: dict) -> str:
    return COMMON.format(business=n.business, agent_job=n.agent_job, qualify=n.qualify, rules=n.rules, booking_word=n.booking.lower(), **values)


def voice_prompt(n: Niche) -> str:
    """With {{placeholders}}: the voice platform fills them in for every call."""
    values = {v: "{{" + v + "}}" for v in ("business_name", "agent_name", "business_facts", "brief")}
    return _common(n, values) + VOICE.format()


def voice_begin() -> str:
    return "{{greeting}}"


def greeting(company: Company) -> str:
    return company.greeting.strip() or f"Thank you for calling {company.name}, this is {company.agent_name}. How can I help you today?"


def voice_variables(company: Company, purpose: str = "", customer_name: str = "", customer_phone: str = "") -> dict[str, str]:
    """The values for one call. All strings: the voice platform takes nothing else."""
    first = customer_name.split()[0] if customer_name else ""
    return {
        "business_name": company.name,
        "agent_name": company.agent_name,
        "business_facts": facts(company),
        "brief": brief(company),
        "company_id": str(company.id),
        "business_time": now(company).strftime("%A %d %B %Y, %H:%M"),   # the business's own clock, not the shared agent's
        "call_purpose": purpose or INBOUND_PURPOSE,
        "customer_name": customer_name,
        "customer_phone": customer_phone,
        "greeting": (f"Hi{' ' + first if first else ''}, this is {company.agent_name} calling from {company.name}." if purpose
                     else greeting(company)),
    }


def chat_parts(company: Company, channel: str, now_said: str, known_phone: str = "") -> tuple[str, str]:
    """(the part that stays the same for this business, the part that changes with the clock and the person)."""
    n = niche(company.niche)
    values = {"business_name": company.name, "agent_name": company.agent_name, "business_facts": facts(company), "brief": brief(company)}
    words = "WhatsApp chat" if channel == "whatsapp" else "chat on the business website"
    phone_line = (f"- Their WhatsApp number is +{known_phone}. Do not ask for their phone number; use this one in tools.\n"
                  if known_phone else "- Ask for their phone number (with country code) before saving or booking.\n")
    return _common(n, values) + CHAT.format(channel_words=words, currency=company.currency or "AED"), CHAT_NOW.format(now=now_said, known_phone=phone_line)


def chat_prompt(company: Company, channel: str, now_said: str, known_phone: str = "") -> str:
    return "".join(chat_parts(company, channel, now_said, known_phone))
