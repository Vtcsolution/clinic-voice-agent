// The front desk dashboard: six pages behind one sidebar.
const $ = (id) => document.getElementById(id);
const LEAD = { hot: "Hot", follow_up: "Follow up", cold: "Cold" };
const REMINDER = { due: "Remind now", scheduled: "Scheduled", sent: "Reminded", confirmed: "Confirmed" };
const TITLES = { overview: "Overview", calls: "Calls", calendar: "Calendar", followups: "Follow-ups", reminders: "Reminders", settings: "Settings" };
const state = { lead: "", week: "" };

// ---------------------------------------------------------------- small tools

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text != null) node.textContent = text;
  return node;
}

function button(label, cls, onClick) {
  const b = el("button", `btn ${cls || ""}`, label);
  b.type = "button";
  b.addEventListener("click", onClick);
  return b;
}

async function api(path, body) {
  const res = await fetch(`/api${path}`, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!res.ok) {
    let why = `The server said ${res.status}.`;
    try { why = (await res.json()).detail || why; } catch { /* no words came back */ }
    throw new Error(typeof why === "string" ? why : "Please check the details and try again.");
  }
  return res.json();
}

let flashTimer;
function flash(message, bad = false) {
  const f = $("flash");
  f.textContent = message;
  f.classList.toggle("bad", bad);
  f.hidden = false;
  clearTimeout(flashTimer);
  flashTimer = setTimeout(() => (f.hidden = true), 5000);
}

async function act(path, body, done) {
  try {
    await api(path, body ?? {});
    if (done) flash(done);
    await show();
  } catch (error) {
    flash(error.message, true);
  }
}

function when(iso) {
  if (!iso) return "";
  const d = new Date(iso.includes("T") ? iso : iso.replace(" ", "T") + "Z");
  return isNaN(d) ? "" : d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

function length(sec) {
  if (sec == null) return "";
  return sec < 60 ? `${sec}s` : `${Math.floor(sec / 60)}m ${sec % 60}s`;
}

function panel(title, rows, empty, link) {
  const p = el("section", "panel");
  const h = el("h2", "", title);
  if (link) { const a = el("a", "", link[0]); a.href = link[1]; h.append(a); }
  p.append(h, ...(rows.length ? rows : [el("div", "blank", empty)]));
  return p;
}

// ---------------------------------------------------------------- rows

function callRow(c) {
  const row = el("div", "row");
  const head = el("div", "head");
  head.append(el("b", "", c.caller_name || c.from_number || "Web caller"));
  head.append(el("span", `pill ${c.lead_status || "none"}`, LEAD[c.lead_status] || (c.ended_at ? "Reading the call…" : "On the call")));
  if (c.booked) head.append(el("span", "pill confirmed", "Visit booked"));
  head.append(el("span", "meta", [when(c.started_at), length(c.duration_sec), c.call_reason].filter(Boolean).join(" · ")));
  row.append(head);
  if (c.summary) row.append(el("p", "", c.summary));
  if (c.follow_up_note) row.append(el("p", "todo", `Next step: ${c.follow_up_note}`));
  if (c.transcript) {
    const d = el("details");
    d.append(el("summary", "", "Read the call"), el("pre", "", c.transcript));
    row.append(d);
  }
  return row;
}

function visitRow(v, withCancel) {
  const row = el("div", "row");
  const head = el("div", "head");
  head.append(el("b", "", `${v.day_said}, ${v.time_said}`), el("span", "meta", [v.patient_name, v.phone, v.new_patient ? "New patient" : ""].filter(Boolean).join(" · ")));
  row.append(head);
  if (v.reason) row.append(el("p", "", v.reason));
  if (withCancel) {
    const a = el("div", "side-actions");
    a.append(button("Cancel visit", "small danger", () => confirmCancel(v)));
    row.append(a);
  }
  return row;
}

// ---------------------------------------------------------------- pages

const pages = {
  async overview() {
    const d = await api("/overview");
    $("sub").textContent = `Today is ${d.today_said}`;
    const s = d.stats;
    const cards = el("div", "cards");
    [["Calls today", s.calls_today, "#calls"], ["Visits booked today", s.booked_today, "#calendar"],
     ["Follow-ups to do", s.followups_open, "#followups", s.followups_open > 0], ["Reminders to send", s.reminders_due, "#reminders", s.reminders_due > 0]]
      .forEach(([name, n, href, warn]) => {
        const c = el("a", `card ${warn ? "warn" : ""}`);
        c.href = href;
        c.append(el("b", "", n), el("span", "", name));
        cards.append(c);
      });
    const cols = el("div", "cols");
    const left = el("div");
    left.append(panel("Latest calls", d.recent_calls.map(callRow), "No calls yet. Make one from the caller demo.", ["All calls", "#calls"]));
    const right = el("div");
    right.append(
      panel("Today's visits", d.visits_today.map((v) => visitRow(v)), "No visits left today.", ["Calendar", "#calendar"]),
      panel("Coming up", d.next_visits.map((v) => visitRow(v)), "Nothing booked yet."),
    );
    cols.append(left, right);
    return [cards, cols];
  },

  async calls() {
    const d = await api(`/calls${state.lead ? `?lead=${state.lead}` : ""}`);
    $("sub").textContent = "Every call the receptionist took, with her summary.";
    const tabs = el("div", "tabs");
    [["", "All", d.counts.all], ["hot", "Hot", d.counts.hot], ["follow_up", "Follow up", d.counts.follow_up], ["cold", "Cold", d.counts.cold]].forEach(([key, name, n]) => {
      const t = el("button", `tab ${state.lead === key ? "on" : ""}`, `${name} (${n})`);
      t.addEventListener("click", () => { state.lead = key; show(); });
      tabs.append(t);
    });
    return [tabs, panel("Calls", d.calls.map(callRow), "No calls here yet.")];
  },

  async calendar() {
    const d = await api(`/calendar${state.week ? `?start=${state.week}` : ""}`);
    $("sub").textContent = `${d.label} · ${d.visits} ${d.visits === 1 ? "visit" : "visits"} booked`;
    $("actions").append(
      button("Previous", "", () => { state.week = d.previous; show(); }),
      button("This week", "", () => { state.week = ""; show(); }),
      button("Next", "", () => { state.week = d.next; show(); }),
    );
    const table = el("table");
    const head = el("tr");
    head.append(el("th"));
    d.days.forEach((day) => {
      const th = el("th", day.today ? "today" : "", day.name);
      th.append(el("b", "", day.number));
      head.append(th);
    });
    table.append(head);
    d.times.forEach((t, i) => {
      const tr = el("tr");
      tr.append(el("td", "hour", t.said));
      d.days.forEach((day) => {
        const slot = day.slots[i];
        const td = el("td", slot.state);
        if (slot.state === "booked") {
          const b = el("button", "slot booked", slot.visit.patient_name);
          b.title = `${slot.visit.patient_name} · ${slot.visit.reason || "visit"}`;
          b.addEventListener("click", () => visitCard(slot.visit));
          td.append(b);
        } else if (slot.state === "open") {
          const b = el("button", "slot open", "+ Add visit");
          b.addEventListener("click", () => addVisit(day, t));
          td.append(b);
        }
        tr.append(td);
      });
      table.append(tr);
    });
    const week = el("div", "week");
    week.append(table);
    return [week, el("p", "note", "Click an empty time to add a visit. Click a visit to see it or cancel it. Striped times are closed.")];
  },

  async followups() {
    const d = await api("/followups");
    $("sub").textContent = "People the team must call back. The receptionist adds them after a call.";
    $("actions").append(button("Add a follow-up", "main-btn", addFollowUp));
    const row = (f) => {
      const r = el("div", `row ${f.status === "done" ? "done" : ""}`);
      const head = el("div", "head");
      head.append(el("b", "", f.name || "Caller"), el("span", "meta", [f.phone, when(f.created_at), f.call_id ? "From a call" : "Added by hand"].filter(Boolean).join(" · ")));
      r.append(head, el("p", "todo", f.note));
      const a = el("div", "side-actions");
      a.append(f.status === "open"
        ? button("Mark as done", "small main-btn", () => act(`/followups/${f.id}/done`, {}, "Marked as done."))
        : button("Open again", "small", () => act(`/followups/${f.id}/open`, {})));
      r.append(a);
      return r;
    };
    return [panel(`To do (${d.open.length})`, d.open.map(row), "Nothing to follow up. Well done."), panel("Done", d.done.map(row), "Nothing done yet.")];
  },

  async reminders() {
    const d = await api("/reminders");
    $("sub").textContent = `Each visit gets a reminder ${d.hours_before} hours before it.`;
    const row = (v) => {
      const r = el("div", "row");
      const head = el("div", "head");
      head.append(el("b", "", v.patient_name), el("span", `pill ${v.state}`, REMINDER[v.state]),
        el("span", "meta", [`${v.day_said}, ${v.time_said}`, v.phone, v.state === "scheduled" ? `due ${v.due_said}` : ""].filter(Boolean).join(" · ")));
      r.append(head, el("div", "msg", v.message));
      const a = el("div", "side-actions");
      if (v.state === "due" || v.state === "scheduled") a.append(button("I reminded them", "small main-btn", () => act(`/reminders/${v.id}/sent`, {}, "Marked as reminded.")));
      if (v.state !== "confirmed") a.append(button("Patient confirmed", "small", () => act(`/reminders/${v.id}/confirmed`, {}, "Marked as confirmed.")));
      if (v.state === "sent" || v.state === "confirmed") a.append(button("Undo", "small", () => act(`/reminders/${v.id}/reset`, {})));
      r.append(a);
      return r;
    };
    const note = el("p", "flash", d.auto
      ? "Reminders are sent to patients automatically."
      : "Automatic texts and calls start when a clinic phone number is connected. Until then, remind the patient yourself and mark it here.");
    return [note, panel(`Remind now (${d.due.length})`, d.due.map(row), "Nobody needs a reminder right now."),
      panel(`Scheduled (${d.scheduled.length})`, d.scheduled.map(row), "No later visits booked."), panel("Reminded or confirmed", d.done.map(row), "None yet.")];
  },

  async settings() {
    const d = await api("/settings");
    $("sub").textContent = "The clinic the receptionist answers for.";
    const facts = el("dl", "facts");
    [["Clinic", d.clinic], ["Phone", d.phone], ["Address", d.address], ["Time zone", d.timezone], ["Receptionist", d.agent], ["Opening hours", d.hours], ["Visit length", `${d.visit_minutes} minutes`]]
      .forEach(([k, v]) => facts.append(el("dt", "", k), el("dd", "", v)));
    const clinic = el("section", "panel");
    clinic.append(el("h2", "", "Clinic details"), facts);
    const links = d.connections.map((c) => {
      const r = el("div", "row");
      const head = el("div", "head");
      head.append(el("b", "", c.name), el("span", `pill ${c.on ? "on" : "off"}`, c.on ? "Connected" : "Not connected"));
      r.append(head, el("p", "", c.note));
      return r;
    });
    return [clinic, panel("Connections", links, ""), el("p", "note", "Clinic details and hours are set by your developer for now.")];
  },
};

// ---------------------------------------------------------------- pop-ups

function ask(title, words, fields, okLabel, onOk) {
  const form = $("form");
  const error = el("p", "error");
  const inputs = {};
  form.replaceChildren(el("h3", "", title));
  if (words) form.append(el("p", "", words));
  fields.forEach((f) => {
    const label = el("label", f.type === "checkbox" ? "check" : "");
    const input = el(f.type === "textarea" ? "textarea" : "input");
    if (f.type !== "textarea") input.type = f.type || "text";
    if (f.type === "textarea") input.rows = 3;
    if (f.required) input.required = true;
    inputs[f.name] = input;
    if (f.type === "checkbox") label.append(input, f.label);
    else label.append(f.label, input);
    form.append(label);
  });
  const ends = el("div", "ends");
  const ok = el("button", "btn main-btn", okLabel);
  ok.type = "submit";
  ends.append(button("Close", "", () => $("dialog").close()), ok);
  form.append(error, ends);
  form.onsubmit = async (event) => {
    event.preventDefault();
    ok.disabled = true;
    error.textContent = "";
    try {
      const values = Object.fromEntries(Object.entries(inputs).map(([k, i]) => [k, i.type === "checkbox" ? i.checked : i.value.trim()]));
      await onOk(values);
      $("dialog").close();
      await show();
    } catch (e) {
      error.textContent = e.message;
      ok.disabled = false;
    }
  };
  $("dialog").showModal();
}

function addVisit(day, t) {
  ask("Add a visit", `${day.name} ${day.number}, ${t.said}`, [
    { name: "patient_name", label: "Patient's full name", required: true },
    { name: "phone", label: "Phone number", type: "tel", required: true },
    { name: "reason", label: "What the visit is for" },
    { name: "new_patient", label: "New patient", type: "checkbox" },
  ], "Book the visit", async (v) => {
    await api("/appointments", { ...v, day: day.day, time: t.time });
    flash("Visit booked.");
  });
}

function visitCard(v) {
  ask(v.patient_name, `${v.day_said}, ${v.time_said} · ${v.phone}${v.reason ? ` · ${v.reason}` : ""}${v.new_patient ? " · New patient" : ""}`, [], "Cancel this visit", async () => {
    await api(`/appointments/${v.id}/cancel`, {});
    flash("Visit cancelled. The time is open again.");
  });
}

function confirmCancel(v) { visitCard(v); }

function addFollowUp() {
  ask("Add a follow-up", "Someone the team must call back.", [
    { name: "name", label: "Name", required: true },
    { name: "phone", label: "Phone number", type: "tel" },
    { name: "note", label: "What to do", type: "textarea", required: true },
  ], "Add", async (v) => {
    await api("/followups", v);
    flash("Follow-up added.");
  });
}

// ---------------------------------------------------------------- the frame

function current() {
  const page = location.hash.replace("#", "");
  return pages[page] ? page : "overview";
}

async function badges() {
  try {
    const s = (await api("/overview")).stats;
    [["n-followups", s.followups_open], ["n-reminders", s.reminders_due]].forEach(([id, n]) => {
      $(id).textContent = n;
      $(id).hidden = !n;
    });
  } catch { /* the page itself shows the error */ }
}

async function show() {
  const page = current();
  document.querySelectorAll("#nav a").forEach((a) => a.classList.toggle("on", a.dataset.page === page));
  $("title").textContent = TITLES[page];
  $("actions").replaceChildren();
  try {
    const parts = await pages[page]();
    if (current() === page) $("page").replaceChildren(...parts);
  } catch (error) {
    $("page").replaceChildren(el("div", "blank", error.message));
  }
  badges();
}

api("/settings").then((s) => { $("clinic").textContent = s.clinic; document.title = `${s.clinic} front desk`; }).catch(() => {});
addEventListener("hashchange", show);
show();
// fresh numbers without a reload, but never while someone is reading a call or filling a form
setInterval(() => { if (!document.querySelector("details[open]") && !$("dialog").open) show(); }, 20000);
