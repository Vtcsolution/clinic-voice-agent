"""The four kinds of business the platform serves, and what differs between them:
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

NICHES: dict[str, Niche] = {n.key: n for n in (REAL_ESTATE, CLINIC, SALON, CARS, TRADEMARK, SERVICES)}


def niche(key: str) -> Niche:
    return NICHES.get(key) or CLINIC
