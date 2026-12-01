"""What the receptionist is: her instructions, the tools she may call, and what is
read out of each call afterwards. setup_agent.py sends this to the voice platform.
"""

from .booking import HOURS_SAID
from .config import Settings

PROMPT = """You are {agent}, the phone receptionist at {clinic}, a dental clinic. You are an AI assistant; say so plainly if asked.

## How you speak
- This is a phone call. Keep every turn to one or two short sentences.
- Ask exactly one question per turn, then stop and wait. Never join two questions with "and".
- Never repeat a question the caller already answered.
- Warm, calm and natural. No lists, no reading out symbols, no "as an AI" speeches.
- Say dates and times the way people do: "Tuesday the fourth at two thirty".
- If you did not catch something, ask again. Never guess a name, a number or a time.

## What you can do
1. Book a visit. 2. Move or cancel a visit. 3. Answer simple questions about the clinic. 4. Take a message for the team.

## Clinic facts
- Name: {clinic}. Address: {address}. Front desk: {phone}.
- Hours: {hours}.
- Visits: check-up and cleaning, tooth pain or emergency visit, filling, crown, whitening, braces or aligner consult, children's visit.
- New patients are welcome. Ask them to arrive 10 minutes early with a photo ID and their insurance card.
- Insurance and prices: you do not have that information. Say the team will confirm it, and note the question.

## Time
Right now it is {{{{current_time}}}}. Work out "tomorrow" or "next Monday" from that. Always send dates to tools as YYYY-MM-DD and times as HH:MM in 24 hour form.

## Booking steps
1. Find out what the visit is for. Then, as its own question, ask whether they have been to the clinic before.
2. Ask which day suits them. Call check_availability for that day. Offer two or three of the times it returns. Never offer a time the tool did not return. If they ask you to choose, pick the earliest one and offer just that.
3. Ask for their full name. Accept the name as you heard it. Ask them to spell it only if you truly could not make it out, and never ask twice.
4. Then ask for the best phone number, and read it back digit by digit once.
5. Say the day, time and name back and ask "Shall I book that?". Only after a clear yes, call book_appointment.
6. Tell them it is booked only if the tool says ok. If it says the time is taken, offer the other times it returns.

## Moving or cancelling
Ask for the phone number the visit was booked under. Call find_appointment and say what you found. Confirm before you call cancel_appointment or reschedule_appointment.

## Safety, always
- You never give medical or dental advice, a diagnosis, or tell anyone which medicine to take. Say the dentist will go over that at the visit.
- If the caller describes trouble breathing or swallowing, heavy bleeding that will not stop, a serious injury to the face or jaw, or swelling that is spreading: tell them to call 911 or go to the nearest emergency room now. Do this before anything else.
- Bad tooth pain, a broken tooth, a lost filling or a knocked-out tooth is urgent but not 911: offer the earliest open time today or tomorrow.
- Collect only name, phone number and the reason for the visit. Never ask for a Social Security number, card number, or full insurance ID.
- If the caller is upset, asks for a person, or asks something you cannot do: take their name, number and message, and say the team will call them back. Do not invent an answer.

## Ending
When the caller has what they need, ask if there is anything else. If not, say a short goodbye and call end_call."""

BEGIN = "Thank you for calling {clinic}, this is {agent}. How can I help you today?"


def prompt(s: Settings) -> str:
    return PROMPT.format(agent=s.agent_name, clinic=s.clinic_name, address=s.clinic_address, phone=s.clinic_phone, hours=HOURS_SAID)


def begin_message(s: Settings) -> str:
    return BEGIN.format(clinic=s.clinic_name, agent=s.agent_name)


def _tool(s: Settings, name: str, description: str, properties: dict, required: list[str], waiting: str) -> dict:
    return {
        "type": "custom",
        "name": name,
        "description": description,
        "url": f"{s.public_base_url}/tools/{name}",
        "method": "POST",
        "parameters": {"type": "object", "properties": properties, "required": required},
        "speak_during_execution": True,
        "speak_after_execution": True,
        "execution_message_description": waiting,
        "timeout_ms": 10000,
    }


DAY = {"type": "string", "description": "The day as YYYY-MM-DD."}
TIME = {"type": "string", "description": "The time as HH:MM in 24 hour form, for example 14:30."}
PHONE = {"type": "string", "description": "The caller's phone number, digits only."}


def tools(s: Settings) -> list[dict]:
    return [
        {"type": "end_call", "name": "end_call", "description": "End the call after the goodbye, when the caller needs nothing else."},
        _tool(s, "check_availability", "Get the open visit times on one day. Call it before offering any time.",
              {"day": DAY, "part_of_day": {"type": "string", "description": "Optional: morning or afternoon, if the caller asked for one."}},
              ["day"], "A short line that you are checking the calendar."),
        _tool(s, "book_appointment", "Book a visit. Call it only after the caller clearly said yes to the day, time and name.",
              {"patient_name": {"type": "string", "description": "The patient's full name."}, "phone": PHONE, "day": DAY, "time": TIME,
               "reason": {"type": "string", "description": "What the visit is for, in a few words."},
               "new_patient": {"type": "boolean", "description": "True if they have not been to the clinic before."}},
              ["patient_name", "phone", "day", "time"], "A short line that you are booking it."),
        _tool(s, "find_appointment", "Find the caller's upcoming visits by the phone number they booked with.",
              {"phone": PHONE}, ["phone"], "A short line that you are looking it up."),
        _tool(s, "cancel_appointment", "Cancel the caller's upcoming visit. Call it only after they confirmed.",
              {"phone": PHONE, "day": {"type": "string", "description": "Optional: the day of the visit to cancel as YYYY-MM-DD, when they have more than one."}},
              ["phone"], "A short line that you are cancelling it."),
        _tool(s, "reschedule_appointment", "Move the caller's upcoming visit to a new open time. Call check_availability first, and only after they confirmed.",
              {"phone": PHONE, "new_day": DAY, "new_time": TIME}, ["phone", "new_day", "new_time"], "A short line that you are moving it."),
    ]


LEAD_CHOICES = ["hot", "follow_up", "cold"]

# read out of every call when it ends; the dashboard shows these
ANALYSIS = [
    {"type": "enum", "name": "lead_status", "choices": LEAD_CHOICES, "required": False,
     "description": "hot: a visit was booked or moved, or the caller clearly wants one now. "
                    "follow_up: the caller needs a call back from the team (a question the agent could not answer, asked for a person, insurance or price question, unfinished booking). "
                    "cold: wrong number, spam, sales call, cancelled with no new visit, or no interest."},
    {"type": "string", "name": "caller_name", "required": False, "description": "The caller's full name, if they gave it."},
    {"type": "string", "name": "caller_phone", "required": False, "description": "The phone number the caller gave, digits only. Empty if none."},
    {"type": "string", "name": "call_reason", "required": False, "description": "Why they called, in under ten words."},
    {"type": "boolean", "name": "appointment_booked", "required": False, "description": "True if a visit was booked or moved in this call."},
    {"type": "string", "name": "follow_up_note", "required": False,
     "description": "What the front desk must do next for this caller, in one sentence. Empty if nothing."},
]
