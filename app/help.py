"""The Help box: "how do I...?" answered in short steps with a button to the right page.

Most questions match a ready answer below: instant, free, and always right. Only a question no ready answer
fits goes to the AI, with these answers as its only source, so it never invents a button that does not exist.
"""

from __future__ import annotations

import re

from .models import Company

# (words people use, title, steps, the page it opens, the button's words)
GUIDE: list[tuple[str, str, list[str], str, str]] = [
    ("whatsapp connect number business api", "Connect WhatsApp",
     ["Open Connect, then WhatsApp.", "In business.facebook.com open WhatsApp Manager, API setup.", "Copy the Phone number ID and make a permanent access token.",
      "Paste both and press Connect. We test them first. From then on the AI answers your WhatsApp."], "#connect/whatsapp", "Open WhatsApp"),
    ("facebook instagram page messenger lead ads meta", "Connect Facebook and Instagram",
     ["Open Integrations, Facebook and Instagram.", "In Meta Business Suite copy your page ID (and Instagram account ID).",
      "Make a page access token with leads, messages and posting permissions.", "Paste them and press Test and connect."], "#integrations", "Open Integrations"),
    ("website chat code widget bubble form install wordpress shopify wix", "Put the AI chat on your website",
     ["Open Connect, Your website.", "Pick your website builder and copy the one line of code (or download the WordPress plugin).",
      "Paste it on your site and press Check my website. Your contact forms then send leads here too."], "#connect/website", "Get the code"),
    ("phone call number voice calls agent answer calls", "Phone calls with the AI",
     ["The AI can answer calls on a phone number and call new leads back.", "Our team connects the number for you, the same day.",
      "Open Connect, Phone calls, and press Ask our team."], "#connect/calls", "Open Phone calls"),
    ("teach learn knowledge faq questions answers website read about business", "Teach the AI about your business",
     ["Open Settings.", "Type your website and press Read my website: the AI fills your services, prices, hours and answers by itself.",
      "Add anything else (parking, payment, rules) in the facts box and save."], "#settings", "Open Settings"),
    ("services prices price list items treatments properties cars products menu", "Add your services and prices",
     ["Open your list (Services, Treatments, Properties...) in the menu under More.", "Press Add, type the name and price, and save.",
      "The AI only offers and prices what is on this list."], "#items", "Open the list"),
    ("hours opening open close timing time days", "Set your opening hours",
     ["Open Settings.", "Set the hours for each day and save.", "The AI only books inside these hours."], "#settings", "Open Settings"),
    ("team invite staff user login employee member", "Invite your team",
     ["Open Team (under More).", "Press Add a person, type their email and save. Each person gets their own login."], "#team", "Open Team"),
    ("book booking appointment calendar schedule viewing session", "Book something by hand",
     ["Press Book on the Home page, or open Bookings.", "Pick the person, the day and a free time, and save.",
      "The customer gets a reminder the day before, if WhatsApp is connected."], "#calendar", "Open Bookings"),
    ("add lead leads contact contacts customer customers patient patients client clients new person where see find all list", "Your leads and customers",
     ["Open Leads (the people in your menu): everyone who called, chatted, wrote or filled a form is there, marked hot, follow up or cold.",
      "To add one yourself, press Add, type the name and phone and save."], "#contacts", "Open Leads"),
    ("import excel csv upload contacts list", "Bring in your contact list",
     ["Open Leads.", "Press Import and paste or upload your list (name, phone, email).", "Download them any time with Export."], "#contacts", "Open Leads"),
    ("follow up followup task reminder call back to do", "Follow-ups",
     ["Open Follow-ups to see what to do today.", "Tick one when it is done. The AI adds follow-ups by itself for hot leads and call-back requests."], "#tasks", "Open Follow-ups"),
    ("campaign broadcast bulk many message offer email blast", "Send one message to many people",
     ["Open Campaigns (under More).", "Pick WhatsApp or email, write the message, choose who gets it, and press Start.",
      "WhatsApp needs an approved template from Meta for this."], "#campaigns", "Open Campaigns"),
    ("social media post posts facebook instagram linkedin twitter x telegram schedule content", "Post on social media",
     ["Open Social media.", "Press New post, write it (or Write with AI), tick the platforms, pick a time and save.",
      "Or press Turn on in one click: the AI writes 3 posts a week and each one waits for your OK."], "#social", "Open Social media"),
    ("autopilot automatic posts ai writes week approve", "Social media autopilot",
     ["Open Social media, Autopilot.", "Pick how many posts a week, the days, the time and the platforms.",
      "Choose Wait for my OK (safer) or Post by itself, and save."], "#social/autopilot", "Open Autopilot"),
    ("picture photo image instagram jpg upload", "Pictures for posts",
     ["Open Social media, Pictures, and press Add pictures.", "Instagram only takes JPG pictures. The autopilot uses your pictures in turn."], "#social/pictures", "Open Pictures"),
    ("x twitter linkedin telegram connect keys token bot", "Connect LinkedIn, X or Telegram",
     ["Open Integrations.", "Each card has short steps: copy the keys from that site, paste them and press Test and connect."], "#integrations", "Open Integrations"),
    ("automation auto reply review google reminder missed call recall", "What runs by itself",
     ["Open Automations (under More).", "Turn on: answer every new lead, rescue missed calls, follow up, ask for reviews, bring people back.",
      "Change the words if you like and press Save."], "#automation", "Open Automations"),
    ("payment link deposit stripe paypal pay customer", "Take deposits",
     ["Open Integrations, Payment link, paste your link from Stripe, PayPal or your bank, and press Test and connect.",
      "Set the deposit % in Automations. The AI sends the link when a deposit is needed."], "#integrations", "Open Integrations"),
    ("plan price pay subscription renew upgrade bill invoice", "Your plan and payment",
     ["Open Plan.", "Pick a plan and pay with PayPal, Payoneer or a bank transfer. PayPal starts it at once."], "#plan", "Open Plan"),
    ("confirm approve request booking ok waiting", "Bookings that wait for your OK",
     ["They are at the top of the Home page.", "Press Confirmed or Not available. The AI tells the customer for you."], "#overview", "Open Home"),
    ("color colour logo theme appearance brand look", "Your colours and logo",
     ["Open Appearance (under More).", "Pick your colour, add your logo and save."], "#appearance", "Open Appearance"),
    ("ai model own key openai gpt gemini claude cost", "Use your own AI key",
     ["Open AI models (under More).", "Pick the provider, paste your key, choose lowest cost or best quality, and press Test.",
      "With your own key there is no reply limit from the plan."], "#ai", "Open AI models"),
    ("report reports results numbers ad ads brings bring best source sources come from", "See your results",
     ["Open Results for this month's numbers, and Ads and sources to see which ad or source brings paying customers.",
      "A summary is emailed to the owners every Monday."], "#results", "Open Results"),
    ("password change sign in login forgot", "Change your password",
     ["Press Change password at the bottom of the menu.", "Type the new one (8 letters or more) and save."], "#overview", "Open Home"),
    ("inbox messages chat reply conversation", "Reply to messages",
     ["Open Inbox. Every website chat, WhatsApp, Messenger and Instagram message is here.",
      "The AI answers by itself. To answer yourself, type and send: the AI stays quiet in that chat until you press Hand back to AI."], "#inbox", "Open Inbox"),
]

_STOP = {"how", "do", "i", "can", "to", "the", "a", "an", "my", "is", "where", "what", "it", "on", "in", "of", "and", "for", "we", "our", "you", "your",
         "me", "with", "add", "set", "make", "want", "please", "kaise", "karna", "kya", "hai", "ko", "se"}


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", text.lower()) if w not in _STOP and len(w) > 1}


def match(question: str) -> list[tuple[int, int]]:
    """Ready answers that fit, best first: (score, index)."""
    q = _words(question)
    scored = []
    for i, (keys, title, *_rest) in enumerate(GUIDE):
        k = _words(keys) | _words(title)
        score = sum(2 if w in k else 0 for w in q) + sum(1 for w in q for kk in k if len(w) > 3 and w != kk and (w in kk or kk in w))
        if score:
            scored.append((score, i))
    return sorted(scored, key=lambda x: (-x[0], x[1]))


def card(i: int) -> dict:
    _, title, steps, link, label = GUIDE[i]
    return {"title": title, "steps": steps, "link": link, "label": label}


def answer(company: Company, question: str, use_ai: bool = True) -> dict:
    question = question.strip()[:400]
    found = match(question)
    if found and found[0][0] >= 2:
        best = card(found[0][1])
        more = [card(i)["title"] for _, i in found[1:3]]
        return {"from": "guide", **best, "more": more}
    if use_ai:
        try:
            from . import llm

            guide = "\n".join(f"- {t} ({link}): " + " ".join(s) for _, t, s, link, _l in GUIDE)
            said = llm.ask(company, "You help a business owner use their CRM dashboard. Answer in at most 4 short numbered steps, in plain words. "
                           "Use only what the guide below says exists; if the guide does not cover it, say our team can help on WhatsApp. "
                           "Never invent pages or buttons. Answer in the language of the question.\n\nGuide:\n" + guide, question, max_tokens=300)
            if said:
                link = next((g[3] for g in GUIDE if g[3] in said), "")
                return {"from": "ai", "title": "Answer", "steps": [said.replace(link, "").strip()] if link else [said], "link": link, "label": "Open the page" if link else "", "more": []}
        except Exception:  # noqa: BLE001  no AI: the team helps
            pass
    return {"from": "none", "title": "Our team can help", "steps": ["We could not find a ready answer to that.", "Send us a message on WhatsApp and we help you, usually within the hour."],
            "link": "", "label": "", "more": [card(i)["title"] for _, i in found[:3]]}


def topics() -> list[dict]:
    return [{"title": t, "link": link} for _, t, _s, link, _l in GUIDE]
