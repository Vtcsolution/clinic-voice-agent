"""The tables. Every business row carries company_id: one company never sees another's data."""

from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, LargeBinary, String, Text, UniqueConstraint, text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


def _id() -> Mapped[int]:
    return mapped_column(Integer, primary_key=True, autoincrement=True)


def _company() -> Mapped[int]:
    return mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)


def _created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), default=utcnow)


class Company(Base):
    __tablename__ = "companies"
    id: Mapped[int] = _id()
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    niche: Mapped[str] = mapped_column(String(30))            # real_estate | clinic | salon | cars
    city: Mapped[str] = mapped_column(String(80), default="Dubai")
    address: Mapped[str] = mapped_column(String(300), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    email: Mapped[str] = mapped_column(String(200), default="")
    website: Mapped[str] = mapped_column(String(300), default="")
    country_code: Mapped[str] = mapped_column(String(4), default="971")
    timezone: Mapped[str] = mapped_column(String(60), default="Asia/Dubai")
    currency: Mapped[str] = mapped_column(String(8), default="AED")
    hours: Mapped[dict] = mapped_column(JSON, default=dict)          # {"0": [["09:00","13:00"], ...], ...} Monday = 0
    slot_minutes: Mapped[int] = mapped_column(Integer, default=30)
    resources: Mapped[list] = mapped_column(JSON, default=list)      # doctors, stylists, agents: who can take a booking
    stages: Mapped[list] = mapped_column(JSON, default=list)         # the lead pipeline, in order
    # the AI agents
    agent_name: Mapped[str] = mapped_column(String(60), default="Sara")
    greeting: Mapped[str] = mapped_column(String(400), default="")
    knowledge: Mapped[str] = mapped_column(Text, default="")         # facts and FAQ the agents may use
    ai_chat_on: Mapped[bool] = mapped_column(Boolean, default=True)
    brief: Mapped[str] = mapped_column(Text, default="")             # the one prompt about this business, typed when the demo is made
    panels: Mapped[list | None] = mapped_column(JSON, default=list, nullable=True)   # the parts this business sees; empty = all (see panels.py)
    voice_agent_id: Mapped[str] = mapped_column(String(80), default="")   # its own voice agent; empty = the niche's shared one
    voice_llm_id: Mapped[str] = mapped_column(String(80), default="")
    voice_from_number: Mapped[str] = mapped_column(String(30), default="")
    chat_key: Mapped[str] = mapped_column(String(40), unique=True)     # public: the website chat bubble uses it
    # WhatsApp
    wa_phone_number_id: Mapped[str] = mapped_column(String(40), default="", index=True)
    wa_token: Mapped[str] = mapped_column(Text, default="")          # encrypted
    wa_reminder_template: Mapped[str] = mapped_column(String(80), default="")
    wa_template_language: Mapped[str] = mapped_column(String(10), default="en")
    reminders_on: Mapped[bool] = mapped_column(Boolean, default=True)
    # Facebook page and Instagram: lead ads, Messenger and Instagram messages
    fb_page_id: Mapped[str] = mapped_column(String(40), default="", index=True)
    ig_account_id: Mapped[str] = mapped_column(String(40), default="", index=True)
    fb_page_token: Mapped[str] = mapped_column(Text, default="")     # encrypted
    # a mailbox that receives portal leads (Property Finder, Bayut, Dubizzle...)
    imap_host: Mapped[str] = mapped_column(String(120), default="")
    imap_user: Mapped[str] = mapped_column(String(200), default="")
    imap_password: Mapped[str] = mapped_column(Text, default="")     # encrypted
    # what runs by itself: see automation.py for the keys
    automation: Mapped[dict] = mapped_column(JSON, default=dict)
    # plan and billing
    plan: Mapped[str] = mapped_column(String(20), default="trial")
    paid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    cal_token: Mapped[str] = mapped_column(String(40), default="", index=True)   # the private calendar feed
    last_report_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    # demo workspaces made for a prospect
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    prospect_email: Mapped[str] = mapped_column(String(200), default="")
    chosen_plan: Mapped[str] = mapped_column(String(20), default="")      # the package a demo picked, waiting for "Start plan"
    chosen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    live_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)   # when the demo became the client's workspace
    site_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)   # our code was found on their website
    theme: Mapped[dict | None] = mapped_column(JSON, default=dict, nullable=True)   # colours, sidebar, icons, menu names (clients.clean_theme)
    billing: Mapped[dict | None] = mapped_column(JSON, default=dict, nullable=True)  # payment reminders already sent
    ai: Mapped[dict | None] = mapped_column(JSON, default=dict, nullable=True)      # their own AI: provider, tier (cheap|best|custom), model, on
    ai_key: Mapped[str] = mapped_column(Text, default="")                           # their own AI key, encrypted
    smtp: Mapped[dict | None] = mapped_column(JSON, default=dict, nullable=True)    # their own email sending: host, port, user, from, name
    smtp_password: Mapped[str] = mapped_column(Text, default="")                    # encrypted
    checks: Mapped[dict | None] = mapped_column(JSON, default=dict, nullable=True)  # the last test of each connection (integrations.py)
    social: Mapped[dict | None] = mapped_column(JSON, default=dict, nullable=True)  # social accounts (no secrets) and the autopilot (social.py)
    social_keys: Mapped[str] = mapped_column(Text, default="")                      # X, LinkedIn and Telegram secrets, encrypted JSON
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = _created()


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = _id()
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=True)
    email: Mapped[str] = mapped_column(String(200), unique=True)
    name: Mapped[str] = mapped_column(String(120), default="")
    password_hash: Mapped[str] = mapped_column(String(300), default="")
    role: Mapped[str] = mapped_column(String(20), default="staff")   # super | owner | staff
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = _created()
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LoginSession(Base):
    __tablename__ = "sessions"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)    # sha256 of the cookie value
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = _created()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MagicLink(Base):
    """A one-click way in: the demo link sent to a prospect, or a staff invite."""
    __tablename__ = "magic_links"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)    # sha256 of the token
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(20), default="demo")  # demo | invite
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    opened: Mapped[int] = mapped_column(Integer, default=0)
    last_opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = _created()


class Contact(Base):
    """A lead, patient, client or buyer: one person a business talks to."""
    __tablename__ = "contacts"
    __table_args__ = (
        Index("one_contact_per_phone", "company_id", "phone", unique=True,
              sqlite_where=text("phone <> ''"), postgresql_where=text("phone <> ''")),
    )
    id: Mapped[int] = _id()
    company_id: Mapped[int] = _company()
    name: Mapped[str] = mapped_column(String(160), default="")
    phone: Mapped[str] = mapped_column(String(30), default="")      # digits with country code, e.g. 971501234567
    email: Mapped[str] = mapped_column(String(200), default="")
    source: Mapped[str] = mapped_column(String(20), default="manual")  # call | chat | whatsapp | form | manual | import
    stage: Mapped[str] = mapped_column(String(40), default="new")
    lead_status: Mapped[str] = mapped_column(String(20), default="")   # hot | follow_up | cold
    value: Mapped[int] = mapped_column(Integer, default=0)            # deal size in the company currency
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    interest: Mapped[str] = mapped_column(String(300), default="")    # what they want, in a few words
    notes: Mapped[str] = mapped_column(Text, default="")
    details: Mapped[dict] = mapped_column(JSON, default=dict)        # niche fields: budget, area, beds, car model...
    language: Mapped[str] = mapped_column(String(10), default="")
    do_not_call: Mapped[bool] = mapped_column(Boolean, default=False)
    no_marketing: Mapped[bool] = mapped_column(Boolean, default=False)   # they wrote STOP
    # where an ad lead came from
    ad_id: Mapped[str] = mapped_column(String(60), default="", index=True)
    ad_name: Mapped[str] = mapped_column(String(200), default="")
    campaign: Mapped[str] = mapped_column(String(200), default="")
    # automatic follow-ups: the next step to send and when; None = not running
    nurture_step: Mapped[int] = mapped_column(Integer, default=0)
    nurture_next_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    review_state: Mapped[str] = mapped_column(String(10), default="")   # '' | asked | done
    rating: Mapped[int] = mapped_column(Integer, default=0)            # 1 to 5, from the review question
    visits: Mapped[int] = mapped_column(Integer, default=0)            # bookings marked done
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class Item(Base):
    """What the business offers: a property, a car, a service or treatment."""
    __tablename__ = "items"
    id: Mapped[int] = _id()
    company_id: Mapped[int] = _company()
    title: Mapped[str] = mapped_column(String(200))
    price: Mapped[int] = mapped_column(Integer, default=0)
    price_note: Mapped[str] = mapped_column(String(60), default="")  # "per year", "from", "per day"
    category: Mapped[str] = mapped_column(String(60), default="")
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    minutes: Mapped[int] = mapped_column(Integer, default=0)          # how long a booking for it takes, if bookable
    recall_days: Mapped[int] = mapped_column(Integer, default=0)      # invite them back this many days after a visit
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = _created()


class Appointment(Base):
    __tablename__ = "appointments"
    __table_args__ = (
        Index("one_booking_per_slot", "company_id", "resource", "day", "time", unique=True,
              sqlite_where=text("status = 'booked'"), postgresql_where=text("status = 'booked'")),
    )
    id: Mapped[int] = _id()
    company_id: Mapped[int] = _company()
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id", ondelete="SET NULL"), index=True, nullable=True)
    item_id: Mapped[int | None] = mapped_column(ForeignKey("items.id", ondelete="SET NULL"), nullable=True)
    resource: Mapped[str] = mapped_column(String(80), default="")
    day: Mapped[date] = mapped_column(Date, index=True)              # the business's own time
    time: Mapped[str] = mapped_column(String(5))                     # HH:MM, 24 hour
    minutes: Mapped[int] = mapped_column(Integer, default=30)
    what: Mapped[str] = mapped_column(String(300), default="")
    status: Mapped[str] = mapped_column(String(20), default="booked")  # booked | cancelled | done | no_show
    source: Mapped[str] = mapped_column(String(20), default="manual")
    call_id: Mapped[str] = mapped_column(String(80), default="")
    reminder_status: Mapped[str] = mapped_column(String(20), default="")  # '' | sent | confirmed | failed
    reminder_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_day: Mapped[date | None] = mapped_column(Date, nullable=True)   # a rental: the day the car comes back
    deposit_status: Mapped[str] = mapped_column(String(12), default="")  # '' | requested | paid
    approval: Mapped[str] = mapped_column(String(12), default="")        # '' | waiting | confirmed | declined (the owner's OK)
    review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)   # ask how it went
    recall_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)   # invite them back
    created_at: Mapped[datetime] = _created()


class Call(Base):
    __tablename__ = "calls"
    id: Mapped[int] = _id()
    company_id: Mapped[int] = _company()
    call_id: Mapped[str] = mapped_column(String(80), unique=True)
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id", ondelete="SET NULL"), index=True, nullable=True)
    direction: Mapped[str] = mapped_column(String(10), default="inbound")  # inbound | outbound | web
    purpose: Mapped[str] = mapped_column(String(300), default="")
    from_number: Mapped[str] = mapped_column(String(30), default="")
    to_number: Mapped[str] = mapped_column(String(30), default="")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ended_because: Mapped[str] = mapped_column(String(80), default="")
    transcript: Mapped[str] = mapped_column(Text, default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    sentiment: Mapped[str] = mapped_column(String(20), default="")
    lead_status: Mapped[str] = mapped_column(String(20), default="")
    caller_name: Mapped[str] = mapped_column(String(160), default="")
    caller_phone: Mapped[str] = mapped_column(String(30), default="")
    reason: Mapped[str] = mapped_column(String(300), default="")
    booked: Mapped[bool] = mapped_column(Boolean, default=False)
    next_step: Mapped[str] = mapped_column(String(500), default="")
    recording_url: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = _created()


class Conversation(Base):
    """A chat on the website or on WhatsApp."""
    __tablename__ = "conversations"
    __table_args__ = (UniqueConstraint("company_id", "channel", "external_id", name="one_conversation"),)
    id: Mapped[int] = _id()
    company_id: Mapped[int] = _company()
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id", ondelete="SET NULL"), index=True, nullable=True)
    channel: Mapped[str] = mapped_column(String(20))                 # web | whatsapp
    external_id: Mapped[str] = mapped_column(String(80))            # the visitor id, or the WhatsApp number
    visitor_name: Mapped[str] = mapped_column(String(160), default="")
    ai_on: Mapped[bool] = mapped_column(Boolean, default=True)       # off = a person took over
    unread: Mapped[int] = mapped_column(Integer, default=0)
    last_message_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    last_customer_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = _created()


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = _id()
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(10))                    # customer | ai | staff | note
    text: Mapped[str] = mapped_column(Text)
    external_id: Mapped[str] = mapped_column(String(120), default="", index=True)  # WhatsApp message id
    status: Mapped[str] = mapped_column(String(20), default="")       # sent | failed (outgoing WhatsApp)
    created_at: Mapped[datetime] = _created()


class Task(Base):
    """A follow-up someone must do: call back, send a brochure, confirm a viewing."""
    __tablename__ = "tasks"
    id: Mapped[int] = _id()
    company_id: Mapped[int] = _company()
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id", ondelete="CASCADE"), index=True, nullable=True)
    title: Mapped[str] = mapped_column(String(500))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(10), default="open")  # open | done
    source: Mapped[str] = mapped_column(String(20), default="manual")
    ref: Mapped[str] = mapped_column(String(80), default="")        # the call id that made it, once per call
    assigned_to: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = _created()
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Activity(Base):
    """One line on a contact's timeline."""
    __tablename__ = "activities"
    id: Mapped[int] = _id()
    company_id: Mapped[int] = _company()
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id", ondelete="CASCADE"), index=True, nullable=True)
    kind: Mapped[str] = mapped_column(String(20))                    # call | chat | whatsapp | booking | note | stage | task | created
    text: Mapped[str] = mapped_column(Text)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = _created()


class Setting(Base):
    """Platform values the app writes itself, e.g. the shared voice agent of each niche."""
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Broadcast(Base):
    """A WhatsApp campaign: one approved template to a group of contacts."""
    __tablename__ = "broadcasts"
    id: Mapped[int] = _id()
    company_id: Mapped[int] = _company()
    name: Mapped[str] = mapped_column(String(160))
    template: Mapped[str] = mapped_column(String(80))
    language: Mapped[str] = mapped_column(String(10), default="en")
    segment: Mapped[dict] = mapped_column(JSON, default=dict)        # {stage, lead_status, source, quiet_days}
    status: Mapped[str] = mapped_column(String(10), default="sending")  # sending | done | stopped
    total: Mapped[int] = mapped_column(Integer, default=0)
    sent: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    channel: Mapped[str] = mapped_column(String(10), default="whatsapp")   # whatsapp | email
    subject: Mapped[str] = mapped_column(String(200), default="")
    body: Mapped[str] = mapped_column(Text, default="")
    opens: Mapped[int] = mapped_column(Integer, default=0)                 # people who opened the email
    send_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = _created()


class BroadcastSend(Base):
    __tablename__ = "broadcast_sends"
    __table_args__ = (UniqueConstraint("broadcast_id", "contact_id", name="one_send"),)
    id: Mapped[int] = _id()
    broadcast_id: Mapped[int] = mapped_column(ForeignKey("broadcasts.id", ondelete="CASCADE"), index=True)
    contact_id: Mapped[int] = mapped_column(ForeignKey("contacts.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(10), default="waiting")  # waiting | sent | failed
    opened: Mapped[bool] = mapped_column(Boolean, default=False)


class AdCost(Base):
    """What was spent on a source or an ad, typed in by the business, for cost per lead."""
    __tablename__ = "ad_costs"
    __table_args__ = (UniqueConstraint("company_id", "key", name="one_cost"),)
    id: Mapped[int] = _id()
    company_id: Mapped[int] = _company()
    key: Mapped[str] = mapped_column(String(200))
    spend: Mapped[int] = mapped_column(Integer, default=0)


class Prospect(Base):
    """A business found on a map, to sell to: not a customer of any company, only the platform admin sees it."""
    __tablename__ = "prospects"
    id: Mapped[int] = _id()
    key: Mapped[str] = mapped_column(String(200), unique=True)      # its website, else its phone, else its name and town
    niche: Mapped[str] = mapped_column(String(30), index=True)
    name: Mapped[str] = mapped_column(String(160))
    city: Mapped[str] = mapped_column(String(80), default="")
    country: Mapped[str] = mapped_column(String(2), default="AE")
    phone: Mapped[str] = mapped_column(String(40), default="")
    whatsapp: Mapped[str] = mapped_column(String(40), default="")
    email: Mapped[str] = mapped_column(String(200), default="")
    website: Mapped[str] = mapped_column(String(300), default="")
    address: Mapped[str] = mapped_column(String(300), default="")
    source: Mapped[str] = mapped_column(String(60), default="")     # osm,tomtom,geoapify,google
    place_id: Mapped[str] = mapped_column(String(120), default="")
    rating: Mapped[float] = mapped_column(Float, default=0)
    reviews: Mapped[int] = mapped_column(Integer, default=0)
    scanned: Mapped[bool] = mapped_column(Boolean, default=False)   # their website was read
    has_chat: Mapped[bool] = mapped_column(Boolean, default=False)
    has_booking: Mapped[bool] = mapped_column(Boolean, default=False)
    site_note: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(12), default="new", index=True)   # new | demo | pitched | replied | won | skipped
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"), nullable=True)   # its demo
    demo_link: Mapped[str] = mapped_column(String(300), default="")
    emailed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    email_opens: Mapped[int] = mapped_column(Integer, default=0)
    email_opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    send_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)   # a pitch waiting for its best time
    queued_subject: Mapped[str] = mapped_column(String(200), default="")
    queued_html: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = _created()


class DemoEvent(Base):
    """One thing the people of a demo did in it (signed in, opened a page, chatted, called). The Greatodeal website reads these."""
    __tablename__ = "demo_events"
    id: Mapped[int] = _id()
    company_id: Mapped[int] = _company()
    kind: Mapped[str] = mapped_column(String(12))                    # signin | page | agents | chat | call | reply | plan
    text: Mapped[str] = mapped_column(String(400), default="")
    created_at: Mapped[datetime] = _created()


class Visit(Base):
    """Someone opened a demo: when, from where, on what."""
    __tablename__ = "visits"
    id: Mapped[int] = _id()
    company_id: Mapped[int] = _company()
    kind: Mapped[str] = mapped_column(String(12))                    # dashboard | page | chat | call
    visitor: Mapped[str] = mapped_column(String(32), index=True)     # the same browser on the same connection
    ip: Mapped[str] = mapped_column(String(60), default="")
    country: Mapped[str] = mapped_column(String(60), default="")
    city: Mapped[str] = mapped_column(String(80), default="")
    browser: Mapped[str] = mapped_column(String(30), default="")
    system: Mapped[str] = mapped_column(String(20), default="")
    device: Mapped[str] = mapped_column(String(12), default="")
    language: Mapped[str] = mapped_column(String(12), default="")
    referrer: Mapped[str] = mapped_column(String(300), default="")
    hits: Mapped[int] = mapped_column(Integer, default=1)
    last_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_at: Mapped[datetime] = _created()


class Announcement(Base):
    """News from the platform to its clients: a new feature, a change. Shown in their bell, emailed if asked."""
    __tablename__ = "announcements"
    id: Mapped[int] = _id()
    title: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str] = mapped_column(String(400), default="")
    plans: Mapped[list | None] = mapped_column(JSON, default=list, nullable=True)   # empty = every plan
    to_demos: Mapped[bool] = mapped_column(Boolean, default=False)
    emailed: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = _created()


class AnnouncementSeen(Base):
    __tablename__ = "announcement_seen"
    id: Mapped[int] = _id()
    company_id: Mapped[int] = _company()
    announcement_id: Mapped[int] = mapped_column(ForeignKey("announcements.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = _created()


class Media(Base):
    """A picture for social posts. Served at /media/<token> so Facebook and Instagram can fetch it."""
    __tablename__ = "media"
    id: Mapped[int] = _id()
    company_id: Mapped[int] = _company()
    token: Mapped[str] = mapped_column(String(40), unique=True)
    mime: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(120), default="")
    size: Mapped[int] = mapped_column(Integer, default=0)
    used: Mapped[int] = mapped_column(Integer, default=0)
    data: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = _created()


class SocialPost(Base):
    """One post to one or more platforms: a draft waiting for the OK, scheduled, posted, partly posted or failed."""
    __tablename__ = "social_posts"
    id: Mapped[int] = _id()
    company_id: Mapped[int] = _company()
    text: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str] = mapped_column(String(400), default="")
    media_id: Mapped[int | None] = mapped_column(ForeignKey("media.id", ondelete="SET NULL"), nullable=True)
    platforms: Mapped[list | None] = mapped_column(JSON, default=list, nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="draft", index=True)
    post_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    results: Mapped[dict | None] = mapped_column(JSON, default=dict, nullable=True)   # per platform: ok, id, url, why, at
    stats: Mapped[dict | None] = mapped_column(JSON, default=dict, nullable=True)     # per platform: likes, comments, shares
    made_by: Mapped[str] = mapped_column(String(10), default="team")                  # team | ai
    tries: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = _created()
