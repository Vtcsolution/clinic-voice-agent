"""The kinds of business the platform serves, and what differs between them:
the words, the lead pipeline, the fields, the hours, the agent's job, and demo data.

Adding a niche = one more entry in NICHES. Nothing else needs to change.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Niche:
    key: str
    label: str                 # "Real estate"
    business: str              # "real estate agency", said by the agent
    contact: str               # what a contact is called: Lead, Patient...
    contacts: str
    booking: str               # Viewing, Appointment...
    bookings: str
    item: str                  # Property, Treatment...
    items: str
    resource: str              # Agent, Doctor...
    resources: str
    stages: list[dict]         # [{"key","label"}], in order; the last two are won and lost
    contact_fields: list[dict]  # [{"key","label","hint"}]
    item_fields: list[dict]
    hours: dict                # Monday = "0"
    slot_minutes: int
    agent_job: str             # the agent's role, in a few lines
    qualify: str               # what the agent learns about a new lead
    rules: str                 # what the agent must never do
    hot: str                   # when a lead is hot, for the call and chat analysis
    sample_resources: list[str] = field(default_factory=list)
    sample_items: list[dict] = field(default_factory=list)
    sample_contacts: list[dict] = field(default_factory=list)
    sample_knowledge: str = ""
    demo_lines: list[str] = field(default_factory=list)   # things to say to the agent in a demo
    pitch: str = ""            # one line for the landing page
    currency: str = "AED"
    country_code: str = "971"
    timezone: str = "Asia/Dubai"
    name_check: bool = False   # has the free "is your brand name at risk?" page
    confirm_first: bool = False   # a booking the AI takes is a request until the owner presses Confirmed
    deposit_percent: int = 0      # the share asked up front; the owner can change it in Automations


def _stages(*pairs: str) -> list[dict]:
    return [{"key": p.split(":")[0], "label": p.split(":")[1]} for p in pairs]


def _f(key: str, label: str, hint: str = "") -> dict:
    return {"key": key, "label": label, "hint": hint}


WEEK = ("0", "1", "2", "3", "4", "5", "6")


def _hours(days: tuple[str, ...], *spans: tuple[str, str]) -> dict:
    return {d: [list(s) for s in spans] for d in days}


REAL_ESTATE = Niche(
    key="real_estate", pitch="Answers property enquiries day and night, qualifies buyers and tenants, matches them to your listings and books viewings with your agents.", label="Real estate", business="real estate agency",
    contact="Lead", contacts="Leads", booking="Viewing", bookings="Viewings",
    item="Property", items="Properties", resource="Agent", resources="Agents",
    stages=_stages("new:New", "contacted:Contacted", "viewing:Viewing booked", "offer:Offer made", "won:Deal closed", "lost:Lost"),
    contact_fields=[
        _f("purpose", "Buy or rent", "buy / rent / invest"), _f("budget", "Budget (AED)"), _f("area", "Area", "Dubai Marina, JVC..."),
        _f("property_type", "Type", "apartment, villa, townhouse"), _f("bedrooms", "Bedrooms"), _f("move_in", "Move in by"),
        _f("finance", "Cash or mortgage"),
    ],
    item_fields=[
        _f("purpose", "Sale or rent"), _f("area", "Area"), _f("type", "Type"), _f("bedrooms", "Bedrooms"),
        _f("bathrooms", "Bathrooms"), _f("size_sqft", "Size (sq ft)"), _f("ref", "Reference"), _f("status", "Ready or off-plan"),
    ],
    hours=_hours(WEEK[:6], ("09:00", "19:00")), slot_minutes=60,
    agent_job=("You answer enquiries for a real estate agency in the UAE. You help people find a property to buy or rent, "
               "answer questions about the listed properties, and book viewings with an agent."),
    qualify=("Learn, one question at a time: buy or rent, the area they like, property type and bedrooms, budget, "
             "when they want to move in, and for buyers whether it is cash or mortgage."),
    rules=("Only talk about properties that search_items returns; never invent a listing, price or availability. "
           "Never promise a price, a discount, a mortgage approval or a return on investment. "
           "Legal, visa and mortgage questions go to the agent: take a note."),
    hot="a viewing was booked, or they want to buy or rent soon with a clear budget",
    sample_resources=["Omar Haddad", "Priya Nair", "James Carter"],
    sample_items=[
        {"title": "2 bed apartment with marina view, Dubai Marina", "price": 2_150_000, "price_note": "", "category": "Apartment",
         "details": {"purpose": "sale", "area": "Dubai Marina", "type": "apartment", "bedrooms": "2", "bathrooms": "3", "size_sqft": "1,320", "ref": "DM-2041", "status": "ready"}},
        {"title": "1 bed apartment, Jumeirah Village Circle", "price": 85_000, "price_note": "per year", "category": "Apartment",
         "details": {"purpose": "rent", "area": "JVC", "type": "apartment", "bedrooms": "1", "bathrooms": "2", "size_sqft": "780", "ref": "JVC-1187", "status": "ready"}},
        {"title": "4 bed villa with garden, Dubai Hills Estate", "price": 7_900_000, "price_note": "", "category": "Villa",
         "details": {"purpose": "sale", "area": "Dubai Hills Estate", "type": "villa", "bedrooms": "4", "bathrooms": "5", "size_sqft": "3,850", "ref": "DH-4410", "status": "ready"}},
        {"title": "Studio near the metro, Business Bay", "price": 62_000, "price_note": "per year", "category": "Apartment",
         "details": {"purpose": "rent", "area": "Business Bay", "type": "apartment", "bedrooms": "0", "bathrooms": "1", "size_sqft": "450", "ref": "BB-0312", "status": "ready"}},
        {"title": "3 bed townhouse, off-plan, payment plan 60/40", "price": 2_600_000, "price_note": "from", "category": "Townhouse",
         "details": {"purpose": "sale", "area": "Dubai South", "type": "townhouse", "bedrooms": "3", "bathrooms": "4", "size_sqft": "2,100", "ref": "DS-7720", "status": "off-plan, handover 2028"}},
        {"title": "2 bed apartment, Downtown with Burj view", "price": 210_000, "price_note": "per year", "category": "Apartment",
         "details": {"purpose": "rent", "area": "Downtown Dubai", "type": "apartment", "bedrooms": "2", "bathrooms": "2", "size_sqft": "1,250", "ref": "DT-5531", "status": "ready"}},
    ],
    sample_contacts=[
        {"name": "Ahmed Al Mansoori", "phone": "971501234501", "stage": "viewing", "lead_status": "hot", "source": "call", "value": 2_150_000,
         "interest": "2 bed in Dubai Marina to buy", "details": {"purpose": "buy", "budget": "2.2M", "area": "Dubai Marina", "bedrooms": "2", "finance": "mortgage"}},
        {"name": "Sophie Turner", "phone": "971551234502", "stage": "contacted", "lead_status": "follow_up", "source": "whatsapp", "value": 85_000,
         "interest": "1 bed to rent in JVC from March", "details": {"purpose": "rent", "budget": "90k", "area": "JVC", "bedrooms": "1", "move_in": "March"}},
        {"name": "Rajesh Kumar", "phone": "971521234503", "stage": "new", "lead_status": "follow_up", "source": "chat", "value": 0,
         "interest": "Off-plan investment, payment plan", "details": {"purpose": "invest", "budget": "2.5M", "finance": "cash"}},
        {"name": "Fatima Hassan", "phone": "971561234504", "stage": "offer", "lead_status": "hot", "source": "call", "value": 7_900_000,
         "interest": "Villa in Dubai Hills", "details": {"purpose": "buy", "budget": "8M", "area": "Dubai Hills", "property_type": "villa", "bedrooms": "4"}},
        {"name": "Mark Evans", "phone": "971581234505", "stage": "lost", "lead_status": "cold", "source": "form", "value": 0,
         "interest": "Studio, budget too low", "details": {"purpose": "rent", "budget": "40k"}},
    ],
    sample_knowledge=("Office: Marina Plaza, Office 1204, Dubai Marina. RERA registered agency.\n"
                      "Viewings are free and take about 45 minutes. Bring an Emirates ID or passport.\n"
                      "Rent is usually paid in 1 to 4 cheques. Agency fee for rentals is 5% of the yearly rent; for sales 2% of the price.\n"
                      "We also help with mortgage pre-approval through partner banks."),
    demo_lines=["I'm looking for a 2 bedroom apartment to buy in Dubai Marina.",
                "Do you have anything to rent in JVC under 90,000?",
                "Can I see the villa in Dubai Hills this Saturday?"],
)

CLINIC = Niche(
    key="clinic", pitch="Books, moves and cancels appointments by doctor, answers insurance and price questions, and sends reminders so fewer patients miss visits.", label="Clinics and doctors", business="medical clinic",
    contact="Patient", contacts="Patients", booking="Appointment", bookings="Appointments",
    item="Treatment", items="Treatments", resource="Doctor", resources="Doctors",
    stages=_stages("new:New enquiry", "booked:Booked", "visited:Visited", "follow_up:Follow-up due", "regular:Regular patient", "lost:Lost"),
    contact_fields=[_f("insurance", "Insurance", "Daman, AXA, Thiqa, self-pay"), _f("doctor", "Preferred doctor"),
                    _f("dob", "Date of birth"), _f("emirates_id_last4", "Emirates ID (last 4)")],
    item_fields=[_f("department", "Department"), _f("doctor", "Doctor")],
    hours={**_hours(WEEK[:5], ("09:00", "13:00"), ("16:00", "21:00")), "5": [["09:00", "14:00"]]}, slot_minutes=30,
    agent_job=("You are the receptionist of a medical clinic in the UAE. You book, move and cancel appointments, "
               "and answer simple questions about the clinic, its doctors and treatments."),
    qualify="Learn, one question at a time: what the visit is for, whether they have been before, a preferred doctor, and their insurance.",
    rules=("Never give medical advice, a diagnosis, or say which medicine to take: the doctor will go over that at the visit. "
           "If someone describes chest pain, trouble breathing, heavy bleeding, a stroke sign or a serious injury, "
           "tell them to call 998 for an ambulance or go to the nearest emergency department now, before anything else. "
           "Collect only name, phone, reason and insurance company. Never ask for card numbers or full ID numbers."),
    hot="an appointment was booked or moved, or they clearly want one soon",
    sample_resources=["Dr. Sara Khan (General)", "Dr. Ahmed Yousef (Dental)", "Dr. Elena Petrova (Dermatology)"],
    sample_items=[
        {"title": "General consultation", "price": 300, "category": "General", "minutes": 30, "details": {"department": "General practice"}},
        {"title": "Dental check-up and cleaning", "price": 350, "category": "Dental", "minutes": 30, "details": {"department": "Dental"}},
        {"title": "Teeth whitening", "price": 1_200, "category": "Dental", "minutes": 60, "details": {"department": "Dental"}},
        {"title": "Dermatology consultation", "price": 450, "category": "Dermatology", "minutes": 30, "details": {"department": "Dermatology"}},
        {"title": "Laser hair removal, full body session", "price": 1_500, "price_note": "per session", "category": "Dermatology", "minutes": 60, "details": {"department": "Dermatology"}},
        {"title": "Blood test package", "price": 499, "category": "Lab", "minutes": 30, "details": {"department": "Lab"}},
    ],
    sample_contacts=[
        {"name": "Mariam Al Suwaidi", "phone": "971501112201", "stage": "booked", "lead_status": "hot", "source": "call", "value": 350,
         "interest": "Dental cleaning", "details": {"insurance": "Daman"}},
        {"name": "John Mathews", "phone": "971551112202", "stage": "new", "lead_status": "follow_up", "source": "whatsapp", "value": 0,
         "interest": "Asked if AXA covers laser", "details": {"insurance": "AXA"}},
        {"name": "Aisha Rahman", "phone": "971521112203", "stage": "follow_up", "lead_status": "follow_up", "source": "chat", "value": 450,
         "interest": "Skin check follow-up in 2 weeks", "details": {"doctor": "Dr. Elena Petrova"}},
        {"name": "Li Wei", "phone": "971561112204", "stage": "regular", "lead_status": "hot", "source": "manual", "value": 1_200,
         "interest": "Whitening, regular patient", "details": {"insurance": "self-pay"}},
    ],
    sample_knowledge=("Address: Al Wasl Road, Jumeirah 1, Dubai. Free parking behind the building.\n"
                      "Insurance accepted: Daman, AXA, MetLife, Cigna, NAS, Neuron. Thiqa for UAE nationals. Self-pay welcome.\n"
                      "New patients: arrive 10 minutes early with an Emirates ID and insurance card.\n"
                      "Emergencies: call 998."),
    demo_lines=["I have a toothache, can I come tomorrow evening?",
                "Do you accept Daman insurance?",
                "I need to move my appointment with Dr. Sara."],
)

SALON = Niche(
    key="salon", pitch="Takes bookings by service and stylist on WhatsApp and the phone, answers prices, and brings regular clients back.", label="Beauty salons and spas", business="beauty salon and spa",
    contact="Client", contacts="Clients", booking="Booking", bookings="Bookings",
    item="Service", items="Services", resource="Stylist", resources="Stylists",
    stages=_stages("new:New", "booked:Booked", "visited:Visited", "regular:Regular", "lost:Lost"),
    contact_fields=[_f("stylist", "Favourite stylist"), _f("hair", "Hair or skin notes"), _f("birthday", "Birthday"), _f("allergies", "Allergies")],
    item_fields=[_f("for", "Ladies / gents / all")],
    hours=_hours(WEEK, ("10:00", "22:00")), slot_minutes=30,
    agent_job=("You take bookings for a beauty salon and spa in the UAE: hair, nails, facials, massage, lashes and brows. "
               "You book, move and cancel appointments and answer questions about services and prices."),
    qualify="Learn, one question at a time: which service, a favourite stylist if any, and the day and time that suits them.",
    rules=("Only offer services and prices that search_items returns. Never promise a result of a treatment. "
           "Ask about allergies only for colour, lashes and skin treatments, and note them."),
    hot="a booking was made, or they want one soon",
    sample_resources=["Maria", "Layla", "Joy"],
    sample_items=[
        {"title": "Haircut and blow-dry", "price": 180, "category": "Hair", "minutes": 60, "details": {"for": "ladies"}},
        {"title": "Full hair colour", "price": 450, "price_note": "from", "category": "Hair", "minutes": 120, "details": {"for": "ladies"}},
        {"title": "Gel manicure", "price": 120, "category": "Nails", "minutes": 45, "details": {"for": "all"}},
        {"title": "Classic facial", "price": 300, "category": "Skin", "minutes": 60, "details": {"for": "all"}},
        {"title": "Moroccan bath", "price": 350, "category": "Spa", "minutes": 60, "details": {"for": "ladies"}},
        {"title": "Lash extensions, full set", "price": 400, "category": "Lashes", "minutes": 90, "details": {"for": "ladies"}},
    ],
    sample_contacts=[
        {"name": "Noura Al Ketbi", "phone": "971501113301", "stage": "regular", "lead_status": "hot", "source": "whatsapp", "value": 450,
         "interest": "Colour every 6 weeks with Maria", "details": {"stylist": "Maria"}},
        {"name": "Emma Wilson", "phone": "971551113302", "stage": "booked", "lead_status": "hot", "source": "chat", "value": 120,
         "interest": "Gel manicure Friday", "details": {}},
        {"name": "Hana Yamamoto", "phone": "971521113303", "stage": "new", "lead_status": "follow_up", "source": "call", "value": 0,
         "interest": "Bridal package price", "details": {}},
    ],
    sample_knowledge=("Address: Al Barsha 1, near Mall of the Emirates. Ladies' floor and gents' floor.\n"
                      "Open every day 10 AM to 10 PM. Card, cash and Apple Pay.\n"
                      "Cancel or move a booking at least 4 hours before, please. Bridal packages on request."),
    demo_lines=["Can I book a haircut with Maria tomorrow at 6?", "How much is a full colour?", "I need to cancel my nails on Friday."],
)

CARS = Niche(
    key="cars", pitch="Answers stock and price questions, books test drives and rental pick-ups, and keeps every buyer and renter followed up.", label="Car rental and dealers", business="car dealership and rental company",
    contact="Customer", contacts="Customers", booking="Test drive", bookings="Test drives",
    item="Car", items="Cars", resource="Sales advisor", resources="Sales advisors",
    stages=_stages("new:New", "contacted:Contacted", "test_drive:Test drive booked", "quote:Quote sent", "won:Sold / rented", "lost:Lost"),
    contact_fields=[_f("purpose", "Buy, rent or lease"), _f("model", "Car they want"), _f("budget", "Budget (AED)"),
                    _f("rental_dates", "Rental dates"), _f("trade_in", "Trade-in car"), _f("licence", "UAE licence or tourist")],
    item_fields=[_f("purpose", "Sale or rent"), _f("make", "Make"), _f("model", "Model"), _f("year", "Year"),
                 _f("km", "Kilometres"), _f("specs", "Specs", "GCC / US / EU")],
    hours=_hours(WEEK[:6], ("09:00", "21:00")), slot_minutes=60,
    agent_job=("You answer enquiries for a car dealership and rental company in the UAE. You help people buy, rent or lease a car, "
               "answer questions about the cars in stock, and book test drives or rental pick-ups."),
    qualify=("Learn, one question at a time: buy, rent or lease; which car or type; budget; for rentals the dates; "
             "and whether they hold a UAE driving licence or are visiting."),
    rules=("Only talk about cars that search_items returns; never invent stock, prices or specs. "
           "Never promise finance approval, insurance terms or a trade-in value: the sales advisor confirms those."),
    hot="a test drive or pick-up was booked, or they want to buy or rent soon with a clear budget",
    sample_resources=["Rashid Al Falasi", "Ken Moreno"],
    sample_items=[
        {"title": "Toyota Land Cruiser GXR 2024", "price": 285_000, "category": "SUV",
         "details": {"purpose": "sale", "make": "Toyota", "model": "Land Cruiser", "year": "2024", "km": "12,000", "specs": "GCC"}},
        {"title": "Nissan Patrol LE Platinum 2023", "price": 310_000, "category": "SUV",
         "details": {"purpose": "sale", "make": "Nissan", "model": "Patrol", "year": "2023", "km": "28,000", "specs": "GCC"}},
        {"title": "Mitsubishi Attrage, daily rental", "price": 89, "price_note": "per day", "category": "Economy",
         "details": {"purpose": "rent", "make": "Mitsubishi", "model": "Attrage", "year": "2025"}},
        {"title": "Range Rover Sport, daily rental", "price": 1_150, "price_note": "per day", "category": "Luxury",
         "details": {"purpose": "rent", "make": "Land Rover", "model": "Range Rover Sport", "year": "2025"}},
        {"title": "Tesla Model 3 Long Range 2024", "price": 159_000, "category": "Electric",
         "details": {"purpose": "sale", "make": "Tesla", "model": "Model 3", "year": "2024", "km": "9,500", "specs": "GCC"}},
    ],
    sample_contacts=[
        {"name": "Khalid Al Nuaimi", "phone": "971501114401", "stage": "test_drive", "lead_status": "hot", "source": "call", "value": 310_000,
         "interest": "Patrol, wants test drive Saturday", "details": {"purpose": "buy", "model": "Nissan Patrol", "budget": "320k", "trade_in": "2019 Prado"}},
        {"name": "Anna Schmidt", "phone": "971551114402", "stage": "quote", "lead_status": "follow_up", "source": "whatsapp", "value": 8_050,
         "interest": "Range Rover rental 7 days", "details": {"purpose": "rent", "rental_dates": "12 to 19 Jan", "licence": "tourist, German licence"}},
        {"name": "Vikram Shah", "phone": "971521114403", "stage": "new", "lead_status": "follow_up", "source": "chat", "value": 0,
         "interest": "Monthly lease, economy car", "details": {"purpose": "lease"}},
    ],
    sample_knowledge=("Showroom: Sheikh Zayed Road, Al Quoz exit, Dubai. Open Monday to Saturday 9 AM to 9 PM.\n"
                      "Rentals: minimum age 21, UAE licence or international licence for visitors, AED 1,500 deposit, free delivery in Dubai.\n"
                      "Sales: bank finance available through partner banks, trade-ins welcome, 1 year warranty on used cars."),
    demo_lines=["Is the Land Cruiser still available? Can I test drive it tomorrow?",
                "I need a car for a week from Monday, what's cheapest?", "Do you take trade-ins?"],
)

SERVICES = Niche(
    key="services", pitch="For any business that sells by enquiry: answers at once, qualifies the lead, books a meeting or a visit, and follows up until they decide.",
    label="Other services", business="service company",
    contact="Lead", contacts="Leads", booking="Meeting", bookings="Meetings",
    item="Service", items="Services", resource="Consultant", resources="Consultants",
    stages=_stages("new:New", "contacted:Contacted", "booked:Meeting booked", "quote:Proposal sent", "won:Won", "lost:Lost"),
    contact_fields=[_f("company", "Their company"), _f("need", "What they need"), _f("budget", "Budget (AED)"), _f("timeline", "When they want to start")],
    item_fields=[_f("includes", "What is included")],
    hours=_hours(WEEK[:5], ("09:00", "18:00")), slot_minutes=30,
    agent_job=("You answer enquiries for a service company in the UAE. You explain the services and prices from the list, "
               "find out what the customer needs, and book a meeting or a call with the team."),
    qualify="Learn, one question at a time: what they need, their company, their budget, and when they want to start.",
    rules=("Only talk about services and prices that search_items returns. Never promise a result, a discount or a delivery date: "
           "the team confirms those."),
    hot="a meeting was booked, or they want to start soon with a clear budget",
    sample_resources=["Zia"],
    sample_items=[
        {"title": "Starter plan", "price": 499, "price_note": "per month", "category": "Plans", "details": {"includes": "AI chat on WhatsApp and website, CRM, 1 user"}},
        {"title": "Growth plan", "price": 999, "price_note": "per month", "category": "Plans", "details": {"includes": "AI call agent, WhatsApp, website chat, CRM, 5 users"}},
        {"title": "Free demo call", "price": 0, "category": "Meetings", "minutes": 30, "details": {"includes": "A walk through your own demo"}},
    ],
    sample_contacts=[],
    sample_knowledge="We set up AI call and chat agents and a CRM for UAE businesses. A free demo is made for each business before they pay.",
    demo_lines=["What does it cost?", "Can I book a demo call tomorrow?"],
)

TRADEMARK = Niche(
    key="trademark", pitch="A free brand name check brings founders in; the AI answers their questions at once, books the consultation, and follows up until they register.",
    label="Trademark and legal services", business="trademark registration firm",
    contact="Lead", contacts="Leads", booking="Consultation", bookings="Consultations",
    item="Service", items="Services", resource="Advisor", resources="Advisors",
    stages=_stages("new:New", "checked:Name checked", "booked:Call booked", "quote:Proposal sent", "won:Client", "lost:Lost"),
    contact_fields=[_f("brand", "Brand name"), _f("risk", "Name check result"), _f("industry", "What they sell"),
                    _f("countries", "Countries", "US, Canada, both"), _f("stage", "Business stage", "idea, launched, selling")],
    item_fields=[_f("includes", "What is included"), _f("countries", "Countries")],
    hours=_hours(WEEK[:5], ("09:00", "17:00")), slot_minutes=30,
    currency="USD", country_code="1", timezone="America/Vancouver", name_check=True,
    agent_job=("You answer enquiries for a firm that registers trademarks in the US and Canada for a flat fee. You explain in plain words "
               "what a trademark protects, the services and prices from the list, and you book a free consultation with an advisor."),
    qualify=("Learn, one question at a time: the brand name, what they sell under it, whether they already sell, "
             "and which countries they need (US, Canada or both)."),
    rules=("You are not a lawyer and you never give a legal opinion: never say a name is safe, available or certain to be registered, "
           "and never say someone is infringing. Say that the advisor will assess it. Only quote prices that search_items returns; "
           "government fees are extra and the advisor confirms them."),
    hot="a consultation was booked, or they already sell under the name and want to file soon",
    sample_resources=["Strategy advisor"],
    sample_items=[
        {"title": "Free consultation", "price": 0, "category": "Calls", "minutes": 30, "details": {"includes": "A call with a strategy advisor about your brand name"}},
        {"title": "Trademark search and assessment", "price": 199, "category": "Search", "details": {"includes": "One registrability check-up of one name", "countries": "US or Canada"}},
        {"title": "Trademark registration package", "price": 995, "price_note": "from", "category": "Registration",
         "details": {"includes": "Unlimited check-ups, filing and follow-through to registration. Government fees are extra.", "countries": "US or Canada"}},
    ],
    sample_contacts=[
        {"name": "Megan Carter", "phone": "+1 415 555 0141", "stage": "booked", "lead_status": "hot", "source": "form", "value": 995,
         "interest": "Name check: Northwind Coffee, high risk", "details": {"brand": "Northwind Coffee", "risk": "high", "industry": "coffee roaster", "countries": "US", "stage": "selling"}},
        {"name": "Daniel Roy", "phone": "+1 604 555 0142", "stage": "checked", "lead_status": "follow_up", "source": "ad", "value": 995,
         "interest": "Name check: Lumen Fitness, needs a closer look", "details": {"brand": "Lumen Fitness", "risk": "medium", "industry": "fitness app", "countries": "both", "stage": "launched"}},
        {"name": "Priya Shah", "phone": "+1 647 555 0143", "stage": "new", "lead_status": "follow_up", "source": "chat", "value": 199,
         "interest": "Asked what a search costs", "details": {"brand": "Saffron and Stone", "industry": "jewellery", "countries": "Canada", "stage": "idea"}},
        {"name": "Tom Becker", "phone": "+1 512 555 0144", "stage": "won", "lead_status": "hot", "source": "form", "value": 995,
         "interest": "Registration package for Becker Tools", "details": {"brand": "Becker Tools", "risk": "low", "industry": "hand tools", "countries": "US", "stage": "selling"}},
    ],
    sample_knowledge=("We register trademarks in the United States and Canada for a flat fee.\n"
                      "A trademark protects a brand name, logo or slogan for the goods and services it is used with.\n"
                      "Government filing fees are separate from our fee and depend on the country and the number of classes.\n"
                      "The first step is a free consultation, or a search and assessment of the name.\n"
                      "Registration usually takes many months because the trademark office examines every application."),
    demo_lines=["I checked my name and it says high risk. What does that mean?", "How much is it to register in the US and Canada?",
                "Can I talk to someone tomorrow morning?"],
)

def _people(*rows: tuple) -> list[dict]:
    """(name, phone, stage, lead mark, source, value, interest, details)"""
    return [{"name": n, "phone": ph, "stage": st, "lead_status": ls, "source": so, "value": v, "interest": i, "details": d} for n, ph, st, ls, so, v, i, d in rows]


BOATS = Niche(
    key="boats", pitch="Answers every 'is it available, how much?' at once, collects people, date, time and hours, and asks you to confirm with one button.",
    label="Boat and yacht rental", business="boat and yacht rental company", confirm_first=True, deposit_percent=50,
    contact="Customer", contacts="Customers", booking="Trip", bookings="Trips", item="Boat", items="Boats", resource="Captain", resources="Captains",
    stages=_stages("new:New", "waiting:Waiting for owner", "booked:Confirmed", "deposit:Deposit paid", "won:Done", "lost:Lost"),
    contact_fields=[_f("people", "People"), _f("date", "Date"), _f("start", "Start time"), _f("hours", "Hours"), _f("trip", "Trip type", "party, family, fishing, sunset"), _f("food", "Food")],
    item_fields=[_f("guests", "Guests"), _f("length", "Length"), _f("minimum", "Minimum hours"), _f("includes", "What is included")],
    hours=_hours(WEEK, ("08:00", "23:00")), slot_minutes=120,
    agent_job=("You answer enquiries for a boat and yacht rental company. You suggest a boat that fits the group, give the price from the list, "
               "explain the deposit, and take the trip request."),
    qualify="Learn, one question at a time: how many people, the date, the start time, how many hours, the trip type (party, family, fishing, sunset) and whether they want food.",
    rules=("Only talk about boats and prices that search_items returns. For any total or deposit call get_quote, and say it is an estimate. "
           "Never promise weather, a route or a captain."),
    hot="a trip was requested with a date, or they asked how to pay the deposit",
    sample_resources=[],
    sample_items=[
        {"title": "55ft Yacht", "price": 900, "price_note": "per hour", "category": "Yacht", "minutes": 120, "details": {"guests": "15", "length": "55 ft", "minimum": "2", "includes": "Captain, crew, soft drinks, ice, speakers"}},
        {"title": "66ft Yacht", "price": 1600, "price_note": "per hour", "category": "Yacht", "minutes": 120, "details": {"guests": "25", "length": "66 ft", "minimum": "2", "includes": "Captain, crew, soft drinks, ice, speakers"}},
        {"title": "Speed boat", "price": 550, "price_note": "per hour", "category": "Boat", "minutes": 120, "details": {"guests": "10", "length": "36 ft", "minimum": "2", "includes": "Captain, water, ice"}},
        {"title": "Fishing trip, 4 hours", "price": 1800, "price_note": "per trip", "category": "Fishing", "minutes": 240, "details": {"guests": "8", "includes": "Captain, rods, bait, water"}},
    ],
    sample_contacts=_people(
        ("Ahmed Al Mansoori", "971500000101", "new", "follow_up", "chat", 2700, "55ft Yacht, 12 people, sunset, 3 hours", {"people": "12", "hours": "3", "trip": "sunset"}),
        ("Sarah Thompson", "971500000102", "waiting", "hot", "whatsapp", 6400, "66ft Yacht, 25 people, party, 4 hours", {"people": "25", "hours": "4", "trip": "party", "food": "Live BBQ"}),
        ("Priya Nair", "971500000104", "deposit", "hot", "call", 3600, "55ft Yacht, 14 people, family, 4 hours", {"people": "14", "hours": "4", "trip": "family"})),
    sample_knowledge=("A 50% deposit secures the date; the rest is paid before boarding.\nFood is extra: live BBQ or buffet per person, ask the team for the menu.\n"
                      "Free cancellation up to 48 hours before the trip. Bad weather: the trip is moved to another day at no cost.\nBring your ID. Children are welcome; life jackets are on board."),
    demo_lines=["Is a boat available Friday for 12 people? How much?", "We are 20 for a birthday, 3 hours at sunset.", "How much is the deposit?"],
)

HOTEL = Niche(
    key="hotel", pitch="Answers room and price questions day and night, takes the stay request with dates and guests, and asks you to confirm before it is booked.",
    label="Hotels and holiday homes", business="hotel and holiday home company", confirm_first=True,
    contact="Guest", contacts="Guests", booking="Stay", bookings="Stays", item="Room", items="Rooms", resource="Front desk", resources="Front desk",
    stages=_stages("new:New enquiry", "waiting:Checking rooms", "booked:Confirmed", "deposit:Deposit paid", "won:Stayed", "lost:Lost"),
    contact_fields=[_f("check_in", "Check-in"), _f("check_out", "Check-out"), _f("guests", "Guests"), _f("room", "Room type"), _f("requests", "Special requests")],
    item_fields=[_f("sleeps", "Sleeps"), _f("beds", "Beds"), _f("view", "View"), _f("includes", "What is included")],
    hours=_hours(WEEK, ("00:00", "23:59")), slot_minutes=60,
    agent_job=("You answer enquiries for a hotel and holiday home company. You explain the rooms and prices from the list, answer questions about the stay, "
               "and take the stay request."),
    qualify="Learn, one question at a time: check-in date, check-out date, how many adults and children, the room type they like, and any special request.",
    rules=("Only talk about rooms and prices that search_items returns. Never promise an upgrade, a view, early check-in or late check-out: the front desk confirms those. "
           "For any total call get_quote with the number of nights, and say it is an estimate."),
    hot="a stay was requested with dates, or they asked how to pay",
    sample_resources=[],
    sample_items=[
        {"title": "Deluxe room", "price": 420, "price_note": "per night", "category": "Rooms", "details": {"sleeps": "2", "beds": "1 king", "view": "City", "includes": "Breakfast, Wi-Fi, pool"}},
        {"title": "Family suite", "price": 780, "price_note": "per night", "category": "Suites", "details": {"sleeps": "4", "beds": "1 king, 2 single", "view": "Sea", "includes": "Breakfast, Wi-Fi, pool, kids club"}},
        {"title": "Two-bedroom holiday home", "price": 950, "price_note": "per night", "category": "Homes", "details": {"sleeps": "5", "beds": "2 bedrooms", "view": "Marina", "includes": "Kitchen, parking, weekly cleaning"}},
    ],
    sample_contacts=_people(
        ("Elena Rossi", "971500000201", "new", "follow_up", "chat", 2340, "Family suite, 3 nights, 2 adults 2 children", {"guests": "2 adults, 2 children", "room": "Family suite"}),
        ("Omar Khalid", "971500000202", "waiting", "hot", "whatsapp", 1260, "Deluxe room, 3 nights, late check-out asked", {"guests": "2", "room": "Deluxe", "requests": "Late check-out"}),
        ("Grace Lee", "971500000203", "deposit", "hot", "call", 6650, "Holiday home, 7 nights", {"guests": "4", "room": "Two-bedroom home"})),
    sample_knowledge=("Check-in from 3 PM, check-out by 12 noon.\nBreakfast 6:30 to 10:30 AM. Pool 7 AM to 9 PM.\nFree cancellation up to 3 days before arrival.\n"
                      "A deposit of one night secures the booking. Airport pick-up can be arranged for a fee. Pets are not allowed."),
    demo_lines=["Do you have a family room from the 20th for 3 nights?", "How much is the deluxe room with breakfast?", "Can I check in early?"],
)

RESTAURANT = Niche(
    key="restaurant", pitch="Takes table bookings and catering enquiries on the phone and WhatsApp, answers menu and opening questions, and reminds guests before they come.",
    label="Restaurants and cafes", business="restaurant",
    contact="Guest", contacts="Guests", booking="Table", bookings="Tables", item="Menu item", items="Menu", resource="Area", resources="Areas",
    stages=_stages("new:New", "contacted:Contacted", "booked:Table booked", "quote:Catering quote sent", "won:Came", "lost:Lost"),
    contact_fields=[_f("party", "People"), _f("occasion", "Occasion"), _f("diet", "Allergies or diet"), _f("catering", "Catering request")],
    item_fields=[_f("includes", "What is in it"), _f("diet", "Diet", "vegetarian, vegan, gluten free")],
    hours=_hours(WEEK, ("12:00", "23:30")), slot_minutes=90,
    agent_job="You answer the phone and messages for a restaurant. You book tables, answer questions about the menu, prices and opening times, and take catering and event enquiries.",
    qualify="Learn, one question at a time: how many people, the day and time, the occasion, and any allergy or diet need.",
    rules="Only talk about dishes and prices that search_items returns. Never promise that a dish is free of an allergen: say the kitchen will confirm.",
    hot="a table was booked, or they asked for a catering or event quote",
    sample_resources=["Indoor", "Terrace"],
    sample_items=[
        {"title": "Mixed grill for two", "price": 165, "category": "Mains", "details": {"includes": "Lamb, chicken, kofta, rice, salad"}},
        {"title": "Set lunch", "price": 59, "category": "Lunch", "details": {"includes": "Starter, main, soft drink"}},
        {"title": "Birthday set menu", "price": 120, "price_note": "per person", "category": "Events", "details": {"includes": "Starters to share, main, dessert, cake service"}},
    ],
    sample_contacts=_people(
        ("Hana Yusuf", "971500000301", "booked", "hot", "call", 600, "Table for 6, birthday", {"party": "6", "occasion": "Birthday"}),
        ("Mark Evans", "971500000302", "quote", "follow_up", "whatsapp", 4800, "Catering for 40 people, office lunch", {"party": "40", "catering": "Office lunch"}),
        ("Lina Farah", "971500000303", "new", "follow_up", "chat", 0, "Asked about vegan options", {"diet": "Vegan"})),
    sample_knowledge="Open every day 12 noon to 11:30 PM. Free parking behind the building.\nGroups of 10 or more need a deposit.\nWe do outside catering for 20 people and more with 3 days notice.\nNo alcohol is served.",
    demo_lines=["A table for 6 tomorrow at 8 PM, it's a birthday.", "Do you have vegan dishes?", "Can you cater an office lunch for 40?"],
)

HOME = Niche(
    key="home", pitch="Answers 'how much, when can you come?' at once, books the visit with the address and the job, and follows up every quote.",
    label="Home services (cleaning, AC, maintenance)", business="home services company",
    contact="Customer", contacts="Customers", booking="Visit", bookings="Visits", item="Service", items="Services", resource="Team", resources="Teams",
    stages=_stages("new:New", "contacted:Contacted", "booked:Visit booked", "quote:Quote sent", "won:Job done", "lost:Lost"),
    contact_fields=[_f("service", "Service"), _f("area", "Area"), _f("property", "Home type", "studio, 2 bed, villa"), _f("problem", "What is wrong"), _f("access", "Access notes")],
    item_fields=[_f("includes", "What is included"), _f("unit", "Priced per", "hour, visit, unit")],
    hours=_hours(WEEK[:6], ("08:00", "20:00")), slot_minutes=120,
    agent_job="You answer enquiries for a home services company (cleaning, AC, plumbing, electrical, pest control, handyman). You explain the services and prices from the list and book a visit.",
    qualify="Learn, one question at a time: which service, the area and building, the home type and size, what the problem is, and when they want the visit.",
    rules="Only quote prices that search_items returns. For repairs, never give a final price before the visit: say the technician will confirm after checking.",
    hot="a visit was booked, or the job is urgent (leak, no AC, no power)",
    sample_resources=["Team A", "Team B"],
    sample_items=[
        {"title": "Home cleaning", "price": 35, "price_note": "per hour, per cleaner", "category": "Cleaning", "minutes": 180, "details": {"includes": "2 cleaners minimum 2 hours, materials on request", "unit": "hour"}},
        {"title": "AC service", "price": 120, "price_note": "per unit", "category": "AC", "minutes": 60, "details": {"includes": "Filter clean, gas check, drain flush", "unit": "unit"}},
        {"title": "Plumber or electrician visit", "price": 150, "price_note": "first hour", "category": "Repairs", "minutes": 60, "details": {"includes": "Check and small fixes; parts are extra", "unit": "visit"}},
        {"title": "Deep cleaning, 2 bedroom", "price": 650, "category": "Cleaning", "minutes": 300, "details": {"includes": "Kitchen, bathrooms, windows inside", "unit": "visit"}},
    ],
    sample_contacts=_people(
        ("Fatima Noor", "971500000401", "booked", "hot", "whatsapp", 360, "AC service, 3 units", {"service": "AC", "area": "JVC", "property": "2 bed"}),
        ("James Carter", "971500000402", "quote", "follow_up", "call", 1800, "Deep clean, villa move-out", {"service": "Deep cleaning", "area": "Arabian Ranches", "property": "Villa"}),
        ("Ravi Menon", "971500000403", "new", "hot", "chat", 150, "Water leak under the sink, urgent", {"service": "Plumbing", "problem": "Leak under sink"})),
    sample_knowledge="We cover all of Dubai and Sharjah. Same-day visits when a team is free.\nPayment by card or cash after the job. Repairs carry a 30-day warranty on the work.\nA visit cancelled less than 2 hours before is charged AED 50.",
    demo_lines=["My AC is not cooling, can someone come today?", "How much is cleaning for a 2 bedroom flat?", "I need a deep clean before I move out."],
)

FITNESS = Niche(
    key="fitness", pitch="Answers membership and class questions, books the free trial visit, and follows up every person who came once and did not join.",
    label="Gyms and fitness studios", business="gym and fitness studio",
    contact="Lead", contacts="Leads", booking="Trial visit", bookings="Trial visits", item="Membership", items="Memberships and classes", resource="Trainer", resources="Trainers",
    stages=_stages("new:New", "contacted:Contacted", "booked:Trial booked", "quote:Offer sent", "won:Member", "lost:Lost"),
    contact_fields=[_f("goal", "Goal", "lose weight, build muscle, fitness"), _f("experience", "Experience"), _f("times", "Preferred times"), _f("interest", "Class or personal training")],
    item_fields=[_f("includes", "What is included"), _f("term", "Term", "monthly, 3 months, yearly")],
    hours=_hours(WEEK, ("06:00", "23:00")), slot_minutes=60,
    agent_job="You answer enquiries for a gym and fitness studio. You explain memberships, classes and personal training from the list, and book a free trial visit.",
    qualify="Learn, one question at a time: their goal, whether they trained before, the times that suit them, and whether they want classes, the gym or personal training.",
    rules="Only quote prices that search_items returns. Never give medical or diet advice and never promise a result: say the trainer will make a plan.",
    hot="a trial visit was booked, or they want to join this week",
    sample_resources=["Coach Sam", "Coach Nadia"],
    sample_items=[
        {"title": "Monthly membership", "price": 299, "price_note": "per month", "category": "Membership", "details": {"includes": "Gym, classes, lockers", "term": "monthly"}},
        {"title": "Yearly membership", "price": 2490, "price_note": "per year", "category": "Membership", "details": {"includes": "Gym, classes, 2 trainer sessions", "term": "yearly"}},
        {"title": "Personal training, 10 sessions", "price": 1800, "category": "Training", "details": {"includes": "One to one, plan included"}},
        {"title": "Free trial visit", "price": 0, "category": "Trial", "minutes": 60, "details": {"includes": "Tour and one class"}},
    ],
    sample_contacts=_people(
        ("Yousef Ali", "971500000501", "booked", "hot", "chat", 2490, "Trial tomorrow, wants yearly", {"goal": "Build muscle"}),
        ("Maria Costa", "971500000502", "quote", "follow_up", "whatsapp", 1800, "Personal training offer sent", {"goal": "Lose weight", "interest": "Personal training"}),
        ("Tom Reed", "971500000503", "new", "follow_up", "call", 299, "Asked about ladies-only hours", {})),
    sample_knowledge="Open every day 6 AM to 11 PM. Ladies-only hours 9 to 11 AM on weekdays.\nMemberships can be frozen for up to 30 days a year. Towels and lockers are free. Parking is free for 2 hours.",
    demo_lines=["How much is a membership?", "Can I come for a free trial tomorrow evening?", "Do you have ladies-only hours?"],
)

EDUCATION = Niche(
    key="education", pitch="Answers course and fee questions from parents and students, books the assessment or trial class, and follows up until they enrol.",
    label="Schools, tutoring and training", business="training and tutoring centre",
    contact="Enquiry", contacts="Enquiries", booking="Trial class", bookings="Trial classes", item="Course", items="Courses", resource="Teacher", resources="Teachers",
    stages=_stages("new:New", "contacted:Contacted", "booked:Trial booked", "quote:Fees sent", "won:Enrolled", "lost:Lost"),
    contact_fields=[_f("student", "Student name"), _f("age", "Age or grade"), _f("subject", "Subject or course"), _f("level", "Level"), _f("times", "Preferred days and times")],
    item_fields=[_f("includes", "What is included"), _f("ages", "Ages or grades"), _f("schedule", "Schedule")],
    hours=_hours(WEEK[:6], ("09:00", "20:00")), slot_minutes=60,
    agent_job="You answer enquiries for a training and tutoring centre. You explain the courses, schedules and fees from the list and book a trial class or an assessment.",
    qualify="Learn, one question at a time: who the student is and their age or grade, the subject or course, their level, and the days and times that suit them.",
    rules="Only quote fees that search_items returns. Never promise a grade, a score or a certificate result.",
    hot="a trial class or assessment was booked, or they asked how to enrol and pay",
    sample_resources=["Ms. Rana", "Mr. David"],
    sample_items=[
        {"title": "Maths tutoring, grades 6 to 10", "price": 150, "price_note": "per hour", "category": "Tutoring", "minutes": 60, "details": {"ages": "Grades 6 to 10", "schedule": "After school and weekends"}},
        {"title": "IELTS preparation, 6 weeks", "price": 2200, "category": "Courses", "details": {"includes": "24 hours of class, 3 mock tests", "schedule": "Mon, Wed, Sat evenings"}},
        {"title": "Free trial class", "price": 0, "category": "Trial", "minutes": 60, "details": {"includes": "Level check and one class"}},
    ],
    sample_contacts=_people(
        ("Aisha Rahman", "971500000601", "booked", "hot", "whatsapp", 1800, "Maths for her son, grade 8", {"student": "Zayd", "age": "Grade 8", "subject": "Maths"}),
        ("Daniel Kim", "971500000602", "quote", "follow_up", "chat", 2200, "IELTS, needs 7.0 by March", {"subject": "IELTS", "level": "6.0 now"}),
        ("Nora Saleh", "971500000603", "new", "follow_up", "call", 0, "Asked about weekend classes", {})),
    sample_knowledge="Classes are in small groups of up to 6, or one to one.\nFees are paid monthly in advance. A missed class can be moved with 24 hours notice.\nOnline classes are available for every course.",
    demo_lines=["My son is in grade 8 and needs help with maths.", "How much is the IELTS course and when does it start?", "Can we try one class first?"],
)

TRAVEL = Niche(
    key="travel", pitch="Answers tour and price questions in any language, takes the booking request with date and group size, and asks you to confirm before it is booked.",
    label="Tours and travel", business="tours and travel company", confirm_first=True,
    contact="Traveller", contacts="Travellers", booking="Tour", bookings="Tours", item="Tour", items="Tours", resource="Guide", resources="Guides",
    stages=_stages("new:New", "waiting:Checking places", "booked:Confirmed", "deposit:Paid", "won:Done", "lost:Lost"),
    contact_fields=[_f("date", "Date"), _f("people", "Adults and children"), _f("pickup", "Pick-up place"), _f("language", "Language"), _f("requests", "Special requests")],
    item_fields=[_f("includes", "What is included"), _f("duration", "How long"), _f("pickup", "Pick-up")],
    hours=_hours(WEEK, ("07:00", "22:00")), slot_minutes=240,
    agent_job="You answer enquiries for a tours and travel company. You explain the tours and prices from the list and take the booking request.",
    qualify="Learn, one question at a time: which tour, the date, how many adults and children, the hotel or pick-up place, and any special request.",
    rules="Only talk about tours and prices that search_items returns. Never promise weather, wildlife sightings or visa approval.",
    hot="a tour was requested with a date, or they asked how to pay",
    sample_resources=[],
    sample_items=[
        {"title": "Evening desert safari", "price": 180, "price_note": "per person", "category": "Desert", "minutes": 360, "details": {"includes": "Pick-up, dune drive, BBQ dinner, show", "duration": "6 hours"}},
        {"title": "Abu Dhabi city tour", "price": 220, "price_note": "per person", "category": "City", "minutes": 480, "details": {"includes": "Guide, transport, mosque visit", "duration": "8 hours"}},
        {"title": "Private dhow dinner cruise", "price": 2500, "price_note": "per group", "category": "Cruise", "minutes": 120, "details": {"includes": "Up to 20 guests, buffet dinner", "duration": "2 hours"}},
    ],
    sample_contacts=_people(
        ("Lucas Meyer", "971500000701", "waiting", "hot", "whatsapp", 720, "Desert safari, 4 adults, Friday", {"people": "4 adults", "pickup": "Marina hotel"}),
        ("Sofia Ivanova", "971500000702", "new", "follow_up", "chat", 880, "City tour, 2 adults 2 children", {"people": "2 adults, 2 children", "language": "Russian"}),
        ("Chen Wei", "971500000703", "deposit", "hot", "call", 2500, "Private dhow cruise, anniversary", {"people": "12"})),
    sample_knowledge="Hotel pick-up and drop-off are included in Dubai and Abu Dhabi city.\nChildren under 4 are free; ages 4 to 11 pay half.\nFree cancellation up to 24 hours before. Bring your passport or Emirates ID.",
    demo_lines=["How much is the desert safari for 4 people on Friday?", "Do you pick up from my hotel?", "Is the city tour good for children?"],
)

NICHES: dict[str, Niche] = {n.key: n for n in (REAL_ESTATE, CLINIC, SALON, CARS, BOATS, HOTEL, RESTAURANT, HOME, FITNESS, EDUCATION, TRAVEL, TRADEMARK, SERVICES)}


def niche(key: str) -> Niche:
    return NICHES.get(key) or CLINIC
