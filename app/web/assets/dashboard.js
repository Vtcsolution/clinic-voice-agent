// The clinic's dashboard: calls with their summary and lead mark, and the visits booked.
const $ = (id) => document.getElementById(id);
const LEAD = { hot: "Hot", follow_up: "Follow up", cold: "Cold" };

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text != null) node.textContent = text;
  return node;
}

function when(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return isNaN(d) ? "" : d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

function length(sec) {
  if (sec == null) return "";
  return sec < 60 ? `${sec}s` : `${Math.floor(sec / 60)}m ${sec % 60}s`;
}

function callRow(c) {
  const row = el("div", "row");
  const head = el("div", "head");
  head.append(el("b", "", c.caller_name || c.from_number || "Web caller"));
  head.append(el("span", `pill ${c.lead_status || "none"}`, LEAD[c.lead_status] || (c.ended_at ? "Reading the call…" : "On the call")));
  if (c.booked) head.append(el("span", "pill hot", "Visit booked"));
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

function visitRow(v) {
  const row = el("div", "row");
  const head = el("div", "head");
  head.append(el("b", "", `${v.day_said}, ${v.time_said}`), el("span", "meta", [v.patient_name, v.phone, v.new_patient ? "New patient" : ""].filter(Boolean).join(" · ")));
  row.append(head);
  if (v.reason) row.append(el("p", "", v.reason));
  return row;
}

async function load() {
  const res = await fetch("/api/dashboard");
  if (!res.ok) return;
  const data = await res.json();
  $("clinic").textContent = data.clinic;
  const s = data.stats;
  $("stats").replaceChildren(...[["Calls", s.calls], ["Visits booked", s.booked], ["Hot", s.hot], ["Follow up", s.follow_up], ["Cold", s.cold]].map(([name, n]) => {
    const box = el("div", "stat");
    box.append(el("b", "", n), el("span", "", name));
    return box;
  }));
  $("calls").replaceChildren(...(data.calls.length ? data.calls.map(callRow) : [el("div", "blank", "No calls yet. Make one from the demo page.")]));
  $("visits").replaceChildren(...(data.appointments.length ? data.appointments.map(visitRow) : [el("div", "blank", "No visits booked yet.")]));
}

// keep an open "Read the call" open across refreshes by not refreshing while one is open
load();
setInterval(() => { if (!document.querySelector("details[open]")) load(); }, 15000);
