"""The parts of the product a business sees. A demo can show only what the prospect
asked for (only the call agent, only the chatbot...). Nothing ticked = everything."""

from .models import Company

# key, the name shown to you, the menu pages it holds
PANELS: list[tuple[str, str, tuple[str, ...]]] = [
    ("calls", "AI call agent", ("calls",)),
    ("chat", "AI chat and WhatsApp", ("inbox",)),
    ("crm", "Leads and pipeline", ("pipeline", "contacts", "tasks")),
    ("bookings", "Bookings and reminders", ("calendar", "items", "reminders")),
    ("grow", "Results, ads, campaigns, automations", ("results", "sources", "campaigns", "automation")),
    ("social", "Social media posting", ("social",)),
]
KEYS = [p[0] for p in PANELS]


def clean(values: list | None) -> list[str]:
    """Only known keys, in order. Everything ticked is the same as nothing ticked: all of it."""
    picked = [k for k in KEYS if k in (values or [])]
    return [] if len(picked) == len(KEYS) else picked


def shown(company: Company) -> list[str]:
    return clean(company.panels) or list(KEYS)


def has(company: Company, key: str) -> bool:
    return key in shown(company)


def hidden_pages(company: Company) -> list[str]:
    on = shown(company)
    return [page for key, _, pages in PANELS if key not in on for page in pages]


def listing() -> list[dict]:
    return [{"key": k, "label": label} for k, label, _ in PANELS]
