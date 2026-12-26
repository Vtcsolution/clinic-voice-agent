// The dashboard: one page app behind a sidebar. Hash routes: #overview, #contact/12, #inbox/3 ...

import { tr, lang, setLang } from "/static/i18n.js";

const ICONS = {
  chart: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
  target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.5"/>',
  send: '<path d="M22 2 11 13"/><path d="M22 2 15 22l-4-9-9-4Z"/>',
  bolt: '<path d="M13 2 4 14h7l-1 8 9-12h-7Z"/>',
  card: '<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M2 10h20"/>',
  home: '<path d="M3 11 12 4l9 7"/><path d="M5 10v10h14V10"/>',
  board: '<rect x="3" y="4" width="5" height="16" rx="1.5"/><rect x="10" y="4" width="5" height="11" rx="1.5"/><rect x="17" y="4" width="4" height="7" rx="1.5"/>',
  people: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14a6 6 0 0 1 3.5 6"/>',
  chat: '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12Z"/>',
  phone: '<path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 1.9.7 2.8a2 2 0 0 1-.5 2.1L8.1 9.9a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.8.7a2 2 0 0 1 1.7 2Z"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
  check: '<path d="M9 11l3 3 8-8"/><path d="M20 12v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h9"/>',
  tag: '<path d="M20.6 13.4 13.4 20.6a2 2 0 0 1-2.8 0L3 13V3h10l7.6 7.6a2 2 0 0 1 0 2.8Z"/><circle cx="7.5" cy="7.5" r="1.5"/>',
  bell: '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 8 3 8H3s3-1 3-8"/><path d="M10 20a2 2 0 0 0 4 0"/>',
  team: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1"/>',
  building: '<rect x="4" y="3" width="16" height="18" rx="1.5"/><path d="M9 8h1M14 8h1M9 12h1M14 12h1M10 21v-4h4v4"/>',
  plug: '<path d="M9 2v6M15 2v6M6 8h12v4a6 6 0 0 1-12 0Z"/><path d="M12 18v4"/>',
  mic: '<path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3Z"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
  note: '<path d="M4 4h16v12l-4 4H4Z"/><path d="M16 20v-4h4"/>',
  star: '<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9Z"/>',
  share: '<circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="m8.6 13.5 6.8 4M15.4 6.5l-6.8 4"/>',
  brush: '<path d="M18.4 2.6a2 2 0 0 1 2.9 2.9L11 15.8 8.2 13Z"/><path d="M7 14.5c-2 0-3.5 1.6-3.5 3.6 0 1.3-.8 2.2-1.5 2.4 1 .9 2.5 1.5 4 1.5 2.6 0 4.5-1.9 4.5-4.4Z"/>',
};
const icon = (name) => {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("viewBox", "0 0 24 24");
  s.setAttribute("class", "i");
  s.innerHTML = ICONS[name] || "";
  return s;
};
const $ = (id) => document.getElementById(id);
const LEAD = { hot: "Hot", follow_up: "Follow up", cold: "Cold", "": "Not marked" };
const SOURCE = { call: "Call", chat: "Website chat", whatsapp: "WhatsApp", ad: "Meta ad", portal: "Portal", messenger: "Messenger", instagram: "Instagram", form: "Form", manual: "Added by hand", import: "Import", walk_in: "Walk-in", referral: "Referral" };
const KIND_ICON = { call: "phone", chat: "chat", whatsapp: "chat", booking: "calendar", note: "note", stage: "board", task: "check", created: "star", social: "share" };
const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

const S = { me: null, poll: null };

// ---------------------------------------------------------------- small tools

function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "html") el.innerHTML = v;
    else el.setAttribute(k, v === true ? "" : (k === "placeholder" || k === "title" ? tr(String(v)) : v));
  }
  for (const kid of kids.flat()) {
    if (kid == null || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(tr(String(kid))));
  }
  return el;
}
const btn = (label, onclick, cls = "") => h("button", { type: "button", class: `btn ${cls}`, onclick }, label);
const pill = (text, cls = "") => h("span", { class: `pill ${cls}` }, text);
const leadPill = (k) => pill(LEAD[k || ""] || k, k || "");

async function api(path, method = "GET", body) {
  const opts = { method, headers: {} };
  if (body !== undefined || method !== "GET") {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body ?? {});
  }
  const res = await fetch(path, opts);
  if (res.status === 401) { location.href = "/login"; throw new Error("Please sign in."); }
  if (!res.ok) {
    let why = `The server said ${res.status}.`;
    try {
      const d = (await res.json()).detail;
      why = typeof d === "string" ? d : Array.isArray(d) ? d.map((x) => `${(x.loc || []).slice(-1)[0]}: ${x.msg}`).join(", ") : why;
    } catch { /* no words came back */ }
    throw new Error(why);
  }
  return res.headers.get("content-type")?.includes("json") ? res.json() : res.text();
}

let flashTimer;
function flash(msg, bad = false) {
  const f = $("flash");
  f.textContent = msg;
  f.classList.toggle("bad", bad);
  f.hidden = false;
  clearTimeout(flashTimer);
  flashTimer = setTimeout(() => (f.hidden = true), 4500);
}

async function act(fn, done) {
  try {
    const out = await fn();
    if (done) flash(done);
    await render();
    return out;
  } catch (e) {
    flash(e.message, true);
  }
}

function when(iso, withTime = true) {
  if (!iso) return "";
  const d = new Date(iso);
  if (isNaN(d)) return "";
  const opts = withTime ? { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" } : { day: "numeric", month: "short", year: "numeric" };
  return d.toLocaleString(undefined, opts);
}
function ago(iso) {
  if (!iso) return "";
  const s = (Date.now() - new Date(iso)) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  if (s < 86400 * 7) return `${Math.floor(s / 86400)}d ago`;
  return when(iso, false);
}
function money(n) {
  const cur = S.me?.company?.currency || "AED";
  if (!n) return "";
  if (n >= 1e6) return `${cur} ${(n / 1e6).toFixed(n % 1e6 ? 2 : 0).replace(/\.?0+$/, "")}M`;
  return `${cur} ${Number(n).toLocaleString()}`;
}
function length(sec) {
  if (sec == null) return "";
  return sec < 60 ? `${sec}s` : `${Math.floor(sec / 60)}m ${sec % 60}s`;
}
const W = () => S.me.company.words;
const stages = () => S.me.company.stages;
const stageLabel = (k) => (stages().find((s) => s.key === k) || {}).label || k;
const copy = async (text, what = "Copied.") => {
  try { await navigator.clipboard.writeText(text); flash(what); } catch { prompt("Copy this:", text); }
};
const waLink = (phone, text = "") => `https://wa.me/${String(phone).replace(/\D/g, "")}${text ? `?text=${encodeURIComponent(text)}` : ""}`;

function panel(title, kids, link) {
  return h("section", { class: "panel" },
    h("h2", {}, title, link ? h("a", { href: link[1] }, link[0]) : null),
    ...(Array.isArray(kids) ? (kids.length ? kids : [h("div", { class: "blank" }, "Nothing here yet.")]) : [kids]));
}

// ---------------------------------------------------------------- dialogs

function field(label, input, hint) {
  return h("label", { class: "f" }, label, input, hint ? h("small", {}, hint) : null);
}
function input(name, value = "", attrs = {}) {
  return h("input", { name, value: value ?? "", ...attrs });
}
function select(name, options, value) {
  const s = h("select", { name });
  for (const [v, label] of options) s.append(h("option", { value: v, selected: String(v) === String(value ?? "") }, label));
  return s;
}

// open a form dialog; onSubmit(values, form) may throw to keep it open
function dialog(title, kids, onSubmit, okLabel = "Save") {
  const d = $("dialog"), f = $("form");
  f.replaceChildren(h("h2", {}, title), ...kids,
    h("div", { class: "row-btns" }, btn(onSubmit ? "Cancel" : "Close", () => d.close()), onSubmit ? h("button", { type: "submit", class: "btn primary" }, okLabel) : null));
  f.onsubmit = async (e) => {
    e.preventDefault();
    if (!onSubmit) return d.close();
    const values = Object.fromEntries(new FormData(f).entries());
    const ok = f.querySelector('button[type="submit"]');
    ok.disabled = true;
    try {
      await onSubmit(values, f);
      d.close();
    } catch (err) {
      flash(err.message, true);
    } finally {
      ok.disabled = false;
    }
  };
  d.showModal();
  return f;
}

// ---------------------------------------------------------------- shell

const FOLDING = ["More"];

function navItems() {
  const items = [];
  if (S.me.company) {
    const w = W();
    // Easy menu: what people use every day on top, setting up below, everything else folded under More.
    items.push(["overview", "Home", "home"], ["inbox", "Inbox", "chat"], ["calls", "AI calls", "phone"], ["contacts", w.contacts, "people"],
      ["calendar", w.bookings, "calendar"], ["tasks", "Follow-ups", "check"], ["social", "Social media", "share"],
      ["group", "Set up"], ["connect", "Connect", "plug"], ["plan", "Plan", "card"],
      ["group", "More"], ["pipeline", "Pipeline", "board"], ["items", w.items, "tag"], ["reminders", "Reminders", "bell"],
      ["results", "Results", "chart"], ["sources", "Ads and sources", "target"], ["campaigns", "Campaigns", "send"], ["automation", "Automations", "bolt"],
      ["integrations", "Integrations", "gear"], ["ai", "AI models", "bolt"], ["team", "Team", "team"], ["settings", "Settings", "gear"], ["appearance", "Appearance", "brush"]);
    // the business's own menu: names, icons, order, what shows
    const menu = S.me.theme?.menu || {};
    for (const it of items) {
      const m = menu[it[0]];
      if (m && it[0] !== "group") { if (m.label) it[1] = m.label; if (m.icon) it[2] = m.icon; }
    }
    for (let i = items.length - 1; i >= 0; i--) if (menu[items[i][0]]?.hidden) items.splice(i, 1);
  }
  // a demo can show only the parts the prospect asked for
  const off = new Set(S.me.company?.hidden_pages || []);
  for (let i = items.length - 1; i >= 0; i--) {
    if (off.has(items[i][0])) items.splice(i, 1);
    else if (items[i][0] === "group" && (i === items.length - 1 || items[i + 1][0] === "group")) items.splice(i, 1);
  }
  if (S.me.user.role === "super") items.push(["group", "Platform"], ["records", "Dashboard", "chart"], ["start", "Start here", "star"], ["clients", "Clients", "card"], ["updates", "Updates to clients", "send"], ["admin", "Companies", "building"], ["find", "Find businesses", "target"], ["platform", "Connections", "plug"]);
  return items;
}

function drawShell() {
  const c = S.me.company;
  applyTheme();
  const logo = S.me.theme?.logo;
  $("logo").replaceChildren(logo ? h("img", { src: logo, alt: "", referrerpolicy: "no-referrer" }) : icon(c ? "mic" : "building"));
  $("company").textContent = c ? c.name : S.me.brand;
  $("niche").textContent = c ? c.niche_label : "Platform admin";
  $("public-page").hidden = !c;
  $("help").hidden = !c;
  $("help").textContent = tr("Help");
  if (c) $("public-page").href = `/c/${c.slug}`;
  $("check-page").hidden = !c?.name_check;
  if (c) $("check-page").href = `/check/${c.slug}`;
  $("password").textContent = tr(S.me.user.has_password ? "Change password" : "Set a password");
  $("logout").textContent = tr("Sign out");
  $("public-page").textContent = tr("Open the AI agents page");
  $("language").textContent = lang() === "ar" ? "English" : "العربية";
  const nav = $("nav");
  // The everyday pages stay in view; "Grow" and "Account" fold away until they are needed.
  const parts = [];
  let fold = null;
  for (const [key, label, ic] of navItems()) {
    if (key === "group") {
      const folds = FOLDING.includes(label);
      const box = h("div", { class: "fold", "data-group": label, hidden: folds && localStorage.getItem(`nav:${label}`) !== "1" });
      parts.push(folds
        ? h("button", { type: "button", class: `group folds ${box.hidden ? "" : "open"}`, onclick: (e) => {
          box.hidden = !box.hidden;
          e.currentTarget.classList.toggle("open", !box.hidden);
          localStorage.setItem(`nav:${label}`, box.hidden ? "0" : "1");
        } }, h("span", {}, label), h("i", { class: "arrow" }))
        : h("div", { class: "group" }, label), box);
      fold = box;
      continue;
    }
    const link = h("a", { href: `#${key}`, "data-page": key }, icon(ic), h("span", {}, label), h("i", { class: "count", id: `n-${key}`, hidden: true }));
    if (fold) fold.append(link); else parts.push(link);
  }
  nav.replaceChildren(...parts);
  const bands = [];
  if (S.me.user.role === "super" && c) {
    bands.push(h("div", { class: "demo-band as-band" }, `You are looking at ${c.name} as the platform admin.`,
      btn("Back to all companies", () => act(async () => { await api("/admin/close", "POST"); await load(); location.hash = "#admin"; }), "small")));
  }
  if (c?.is_demo) {
    bands.push(h("div", { class: "demo-band" },
      h("span", {}, `This is a demo with sample data. Talk to ${c.agent_name}, the AI agent, on `, h("a", { href: `/c/${c.slug}`, target: "_blank" }, "your AI agents page"),
        ": every call and chat lands here."), h("span", { class: "row-btns" }, h("a", { class: "btn small", href: `/c/${c.slug}`, target: "_blank" }, "Try the AI agents"),
        h("a", { class: "btn small see-plans", href: "#plan" }, icon("star"), "See plans"))));
  }
  if (c && S.me.needs_connect && S.shown !== "connect") {
    bands.push(h("div", { class: "demo-band" }, "One last step: connect your website, WhatsApp or Facebook, so your leads come in here by themselves.",
      h("a", { class: "btn small primary", href: "#connect" }, icon("plug"), "Connect now")));
  }
  if (c && S.me.bill) {
    const b = S.me.bill;
    bands.push(h("div", { class: `demo-band ${b.late ? "late-band" : ""}` }, b.text,
      b.pay_link ? h("a", { class: "btn small primary", href: b.pay_link, target: "_blank", rel: "noopener" }, "Pay now")
        : h("a", { class: "btn small", href: waLink(S.me.whatsapp || "", `Hello, I want to renew the plan for ${c.name}.`), target: "_blank", rel: "noopener" }, "Renew on WhatsApp")));
  }
  for (const u of (c && S.me.updates) || []) {
    bands.push(h("div", { class: "demo-band news-band" }, h("span", {}, h("b", {}, `New: ${u.title}. `), u.body, u.link ? h("a", { href: u.link, target: "_blank", rel: "noopener" }, " Learn more") : null),
      btn("Got it", (e) => { e.currentTarget.closest(".news-band").remove(); api(`/api/updates/${u.id}/seen`, "POST").catch(() => {}); S.me.updates = S.me.updates.filter((x) => x.id !== u.id); }, "small")));
  }
  $("bands").replaceChildren(...bands);
}

async function counts() {
  if (!S.me.company) return;
  try {
    const o = await api("/api/overview");
    const set = (k, n) => { const el = $(`n-${k}`); if (el) { el.textContent = n; el.hidden = !n; } };
    set("inbox", o.stats.unread);
    set("tasks", o.stats.tasks_open);
  } catch { /* the badge can wait */ }
}

async function load() {
  S.me = await api("/auth/me");
  BELL.heard = null;
  BELL.items = [];
  drawShell();
}

const PAGES = {};
async function render() {
  clearInterval(S.poll);
  const [key, arg] = (location.hash.slice(1) || "").split("?")[0].split("/");
  let page = PAGES[key] ? key : (S.me.company ? "overview" : "start");
  if (!S.me.company && !["admin", "platform", "find", "start", "records", "clients", "updates"].includes(page)) page = "start";
  if (S.me.company?.hidden_pages?.includes(page)) page = "overview";
  if (["find", "start", "records", "clients", "updates"].includes(page) && S.me.user.role !== "super") page = "overview";
  if (S.me.theme?.menu?.[page]?.hidden) page = "overview";
  if (page === "welcome") page = "overview";
  document.querySelectorAll("#nav a").forEach((a) => a.classList.toggle("on", a.dataset.page === (page === "contact" ? "contacts" : page)));
  const here = document.querySelector("#nav a.on")?.closest(".fold");
  if (here?.hidden) { here.hidden = false; here.previousElementSibling?.classList.add("open"); }
  const view = { title: "", sub: "", actions: [], body: [] };
  try {
    await PAGES[page](view, arg);
  } catch (e) {
    view.body = [h("div", { class: "panel" }, h("div", { class: "blank" }, e.message))];
  }
  $("title").textContent = tr(view.title);
  $("sub").textContent = tr(view.sub);
  $("actions").replaceChildren(...view.actions);
  $("page").replaceChildren(...[view.body].flat());
  if (S.shown !== page) {            // a new page slides in; the same page redrawn after a click stays still
    S.shown = page;
    if (S.me.company?.is_demo) api("/api/seen", "POST", { page }).catch(() => {});
    $("page").classList.remove("enter"); void $("page").offsetWidth; $("page").classList.add("enter");
    countUp();
  }
  document.title = `${view.title} - ${S.me.company?.name || S.me.brand}`;
  counts();
}

// ---------------------------------------------------------------- motion and graphs

const CALM = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
function countUp() {
  if (CALM) return;
  document.querySelectorAll("#page .stat b").forEach((el) => {
    const end = Number(el.textContent);
    if (!Number.isInteger(end) || end < 2 || el.textContent.trim() !== String(end)) return;
    const t0 = performance.now(), ms = 600;
    const step = (t) => {
      const k = Math.min(1, (t - t0) / ms);
      el.textContent = Math.round(end * (1 - (1 - k) ** 3));
      if (k < 1 && el.isConnected) requestAnimationFrame(step); else el.textContent = end;
    };
    requestAnimationFrame(step);
  });
}

const SVG = "http://www.w3.org/2000/svg";
const svg = (tag, attrs = {}, ...kids) => {
  const el = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  el.append(...kids);
  return el;
};
const shortDay = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short" });

// One measure per chart, one colour, bars from a zero line. Hover or tap a day for its number.
function barChart(title, labels, values, word) {
  const W0 = 380, H0 = 150, top = 18, base = 122, n = values.length, slot = W0 / n, bw = Math.max(2, Math.min(22, slot - 2));
  const max = Math.max(1, ...values), total = values.reduce((a, b) => a + b, 0);
  const tip = h("div", { class: "tip", hidden: true });
  const g = svg("svg", { viewBox: `0 0 ${W0} ${H0}`, role: "img", "aria-label": `${title}: ${total} in ${n} days` });
  g.append(svg("line", { x1: 0, x2: W0, y1: base + 0.5, y2: base + 0.5, class: "axis" }), svg("line", { x1: 0, x2: W0, y1: top + 0.5, y2: top + 0.5, class: "grid" }));
  values.forEach((v, i) => {
    const hgt = v ? Math.max(3, ((base - top) * v) / max) : 0, x = i * slot + (slot - bw) / 2;
    if (v) g.append(svg("rect", { x, y: base - hgt, width: bw, height: hgt, rx: Math.min(4, bw / 2), class: "bar", style: `animation-delay:${i * 12}ms` }));
    const hit = svg("rect", { x: i * slot, y: 0, width: slot, height: H0, class: "hit", tabindex: -1 });
    const show = () => {
      tip.hidden = false;
      tip.textContent = `${shortDay(labels[i])}: ${v} ${word}`;
      tip.style.left = `${Math.min(88, Math.max(12, ((i + 0.5) / n) * 100))}%`;
    };
    hit.addEventListener("mouseenter", show); hit.addEventListener("click", show);
    g.append(hit);
  });
  [0, Math.floor((n - 1) / 2), n - 1].forEach((i, k) => g.append(Object.assign(
    svg("text", { x: k === 0 ? 0 : k === 1 ? W0 / 2 : W0, y: H0 - 8, class: "lab", "text-anchor": k === 0 ? "start" : k === 1 ? "middle" : "end" }), { textContent: shortDay(labels[i]) })));
  g.append(Object.assign(svg("text", { x: W0, y: 11, class: "lab", "text-anchor": "end" }), { textContent: `most in a day: ${max}` }));
  const box = h("div", { class: "chart" }, g, tip);
  box.addEventListener("mouseleave", () => { tip.hidden = true; });
  return h("section", { class: "panel" }, h("h2", {}, title, h("span", { class: "muted small", style: "font-weight:500" }, `${total} in ${n} days`)), box);
}

function topList(title, rows, blank = "Nothing yet.") {
  const max = Math.max(1, ...rows.map((r) => r.count));
  return panel(title, rows.length ? h("div", { class: "funnel tight" }, ...rows.map((r) => h("div", { class: "st" },
    h("span", {}, r.label), h("div", { class: "track" }, h("div", { class: "fill", style: `width:${(r.count / max) * 100}%` })), h("span", { class: "n" }, r.count))))
    : h("div", { class: "blank" }, blank));
}

// ---------------------------------------------------------------- the admin's dashboard

const REC = { days: 30, tab: "visits" };
PAGES.records = async (v) => {
  const d = await api(`/admin/records?days=${REC.days}`);
  v.title = "Dashboard";
  v.sub = "Your demos, who opened them and from where, what you sent, and how much the AI was used.";
  v.actions = [btn("Make a demo", () => { location.hash = "#admin"; }, "primary")];
  const t = d.totals;
  const tile = (n, label) => h("div", { class: "stat" }, h("b", {}, n ?? 0), h("span", {}, label));
  const place = (x) => [x.city, x.country].filter(Boolean).join(", ") || "Not known";
  const tab = (k, label, n) => h("button", { class: REC.tab === k ? "on" : "", onclick: () => { REC.tab = k; render(); } }, `${label} ${n}`);
  const table = (heads, rows, blank) => h("div", { class: "card tablewrap" }, rows.length
    ? h("table", { class: "t" }, h("thead", {}, h("tr", {}, ...heads.map((x) => h("th", {}, x)))), h("tbody", {}, ...rows))
    : h("div", { class: "blank" }, blank));
  const openDemo = (id) => act(async () => { await api(`/admin/companies/${id}/open`, "POST"); await load(); location.hash = "#overview"; });
  const lists = {
    visits: () => table(["When", "Demo", "What they did", "From", "Browser and device", "Came from"], d.visits.map((x) => h("tr", {},
      h("td", { class: "nowrap" }, when(x.at), x.hits > 1 ? h("div", { class: "muted small" }, `${x.hits} times, last ${ago(x.last_at)}`) : null),
      h("td", {}, h("b", {}, x.company), x.email ? h("div", { class: "muted small" }, x.email) : null),
      h("td", {}, pill(x.did, x.kind === "chat" || x.kind === "call" ? "ok" : x.kind === "dashboard" ? "brand" : "")),
      h("td", { class: "small" }, place(x), h("div", { class: "muted" }, x.ip)),
      h("td", { class: "small" }, `${x.browser} on ${x.system}`, h("div", { class: "muted" }, [x.device, x.language].filter(Boolean).join(", "))),
      h("td", { class: "small soft" }, x.referrer ? x.referrer.replace(/^https?:\/\//, "").slice(0, 40) : "Direct link"))),
    "No visit yet. When someone opens a demo link you sent, it shows here: when, from where and on which browser."),
    demos: () => table(["Demo", "Their details", "Opened", "Used the AI", "What they told the AI", ""], d.demos.map((x) => h("tr", {},
      h("td", {}, h("b", {}, x.name), " ", x.pitched ? pill("Pitched", "follow_up") : null, h("div", { class: "muted small" }, `Made ${when(x.created_at, false)}`)),
      h("td", { class: "small" }, x.email || "", x.phone ? h("div", {}, x.phone) : null),
      h("td", { class: "small" }, x.visits ? pill(`${x.visits} visits`, "ok") : pill("Not opened"), x.last_at ? h("div", { class: "muted" }, `last ${ago(x.last_at)}`) : null),
      h("td", { class: "small" }, `${x.calls} calls, ${x.chats} chats`),
      h("td", { class: "small" }, x.told.length ? x.told.map((p) => h("div", {}, h("b", {}, p.name || "No name"), ` ${[p.phone, p.email].filter(Boolean).join(", ")}`,
        p.interest ? h("div", { class: "muted" }, p.interest) : null)) : h("span", { class: "muted" }, "Nothing yet")),
      h("td", {}, h("div", { class: "row-btns" }, btn("Open", () => openDemo(x.id), "small"), h("a", { class: "btn small", href: `/c/${x.slug}`, target: "_blank", rel: "noopener" }, "AI page"))))),
    "No demo yet. Make one in Companies or in Find businesses."),
    sent: () => table(["Business", "Email", "Sent", "Opened", "Step"], d.sent.map((x) => h("tr", {},
      h("td", {}, h("b", {}, x.name)), h("td", { class: "small" }, x.email),
      h("td", { class: "small nowrap" }, x.at ? when(x.at) : h("span", { class: "muted" }, `Goes ${when(x.send_at)}`)),
      h("td", { class: "small" }, !x.at ? "" : x.opens ? [pill(`Opened ${x.opens}x`, "ok"), h("div", { class: "muted" }, `last ${ago(x.opened_at)}`)] : pill("Not opened yet")),
      h("td", {}, pill(...(STEP[x.status] || [x.status, ""]))))),
    "No email sent yet. Send a pitch from Find businesses."),
  };
  v.body = [
    h("div", { class: "tabs" }, ...[7, 30, 90].map((n) => h("button", { class: REC.days === n ? "on" : "", onclick: () => { REC.days = n; S.shown = ""; render(); } }, `${n} days`))),
    h("div", { class: "stats" },
      tile(t.demos, "Demos made"), tile(t.demos_opened, "Demos opened"), tile(t.visits, "Demo visits"), tile(t.visitors, "Different visitors"),
      tile(t.emails, "Pitch emails sent"), tile(t.email_opened, "Emails opened"), tile(t.calls, "AI calls"), tile(t.chats, "AI chats"),
      tile(t.companies, "Paying companies"), tile(t.won, "Businesses won")),
    h("div", { class: "charts" },
      barChart("Demo visits by day", d.labels, d.series.visits, "visits"), barChart("Demos made by day", d.labels, d.series.demos, "demos"),
      barChart("AI calls by day", d.labels, d.series.calls, "calls"), barChart("AI chats by day", d.labels, d.series.chats, "chats"),
      barChart("Pitch emails by day", d.labels, d.series.emails, "emails")),
    h("div", { class: "charts three" }, topList("Where visitors are", d.top.countries), topList("Browser", d.top.browsers), topList("Device", d.top.devices), topList("What they did", d.top.did)),
    h("div", { class: "tabs", style: "margin-top:16px" }, tab("visits", "Visits", d.visits.length), tab("demos", "Demos", d.demos.length), tab("sent", "Emails sent", d.sent.length)),
    lists[REC.tab](),
  ];
};

// ---------------------------------------------------------------- overview

PAGES.overview = async (v) => {
  const o = await api("/api/overview");
  const w = W();
  v.title = "Home";
  v.sub = o.today_said;
  v.actions = [btn(`Add ${w.contact.toLowerCase()}`, () => contactDialog()), btn(`Book a ${w.booking.toLowerCase()}`, () => bookingDialog(), "primary")];
  const st = o.stats;
  const tile = (n, label) => h("div", { class: "stat" }, h("b", {}, n ?? 0), h("span", {}, label));
  const max = Math.max(1, ...o.pipeline.map((p) => p.count));
  const welcome = location.hash === "#welcome" ? h("div", { class: "panel", style: "margin-bottom:16px" },
    h("h2", {}, `Welcome. This is how ${S.me.company.name} could run with AI agents.`),
    h("ol", { class: "soft", style: "margin:0;padding-left:20px;display:grid;gap:4px" },
      h("li", {}, "Open ", h("a", { href: `/c/${S.me.company.slug}`, target: "_blank" }, "the AI agents page"), ` and talk to ${S.me.company.agent_name}: ask about prices, book a ${w.booking.toLowerCase()}.`),
      h("li", {}, "Come back here: the call or chat is in ", h("a", { href: "#calls" }, "AI calls"), " or ", h("a", { href: "#inbox" }, "Inbox"),
        `, the person in `, h("a", { href: "#contacts" }, w.contacts), ", and the booking in ", h("a", { href: "#calendar" }, w.bookings), "."),
      h("li", {}, "Every lead is marked hot, follow up or cold, with the next step as a follow-up."))) : null;
  const asked = o.waiting || [];
  const waiting = asked.length ? h("section", { class: "panel waiting" },
    h("h2", {}, `Waiting for your OK (${asked.length})`),
    h("p", { class: "soft small", style: "margin:0 0 6px" }, `${S.me.company.agent_name} took these and told each customer the team will check and confirm. Press one button: ${S.me.company.agent_name} sends your answer.`),
    ...asked.map(waitRow)) : null;
  v.body = [
    welcome,
    waiting,
    setupPanel(o.setup || []),
    h("div", { class: "stats" },
      tile(st.new_week, `New ${w.contacts.toLowerCase()} this week`), tile(st.hot, "Hot right now"),
      tile(st.calls_week, "AI calls this week"), tile(st.bookings_week, `${w.bookings} this week`),
      tile(st.ai_booked_week, "Booked by the AI"), tile(st.unread, "Unread messages"), tile(st.tasks_open, "Open follow-ups")),
    h("div", { class: "cols" },
      h("div", { class: "stack" },
        panel("Pipeline", h("div", { class: "funnel" }, ...o.pipeline.map((p) => h("div", { class: "st" },
          h("span", {}, p.label), h("div", { class: "track" }, h("div", { class: "fill", style: `width:${(p.count / max) * 100}%` })),
          h("span", { class: "n" }, `${p.count}${p.value ? " / " + money(p.value) : ""}`)))), ["Open the board", "#pipeline"]),
        panel("Latest activity", o.activity.map((a) => h("div", { class: `item ${a.contact_id ? "link" : ""}`, onclick: () => a.contact_id && (location.hash = `#contact/${a.contact_id}`) },
          h("span", { class: "dot" }, icon(KIND_ICON[a.kind] || "note")),
          h("div", { class: "grow" }, h("div", { class: "t" }, a.contact || "Someone"), h("div", { class: "s" }, a.text)),
          h("span", { class: "m nowrap" }, ago(a.at)))))),
      h("div", { class: "stack" },
        panel(`Today's ${w.bookings.toLowerCase()}`, o.today.map((b) => bookingRow(b)), ["Calendar", "#calendar"]),
        panel("Follow-ups to do", o.tasks.map((t) => taskRow(t)), ["All follow-ups", "#tasks"]))),
  ];
};

function stepRow(n, done, next, title, why, action) {
  return h("div", { class: `step ${done ? "done" : ""} ${next ? "next" : ""}` },
    h("span", { class: "num" }, done ? icon("check") : String(n)),
    h("div", { class: "grow" }, h("div", { class: "t" }, title, next ? pill("Do this next", "brand") : null, done ? pill("Done", "ok") : null), h("div", { class: "s" }, why)),
    action);
}

function progress(steps) {
  const done = steps.filter((s) => s.done).length;
  return h("div", { class: "progress" }, h("div", { class: "track" }, h("div", { class: "fill", style: `width:${(done / Math.max(1, steps.length)) * 100}%` })),
    h("span", {}, `${done} of ${steps.length} done`));
}

function setupPanel(steps) {
  const c = S.me.company, w = W(), hideKey = `setup-hidden:${c.id || c.slug}`;
  if (!steps.length || steps.every((s) => s.done) || localStorage.getItem(hideKey) === "1") return null;
  const owner = S.me.user.role !== "staff";
  const learn = steps.find((s) => s.key === "learn") || {};
  const site = input("url", learn.website || "", { placeholder: "https://yourwebsite.com", style: "max-width:260px" });
  const learnBtn = h("span", { class: "row-btns", style: "justify-content:flex-start" }, site,
    btn("Read it", (e) => act(async () => {
      if (!/^https?:\/\//.test(site.value.trim())) throw new Error("Type your website address, starting with https://");
      e.target.disabled = true; e.target.textContent = tr("Reading, about a minute...");
      try { const o = await api("/api/settings/website", "POST", { url: site.value.trim() }); return o; } finally { e.target.disabled = false; }
    }, "Done. The AI now knows your services, prices and hours. Check them on the list and Settings."), "small primary"));
  const social = steps.find((s) => s.key === "social") || {};
  const text = {
    learn: ["Let the AI learn your business", "Type your website. The AI reads it and fills your services, prices, hours and answers by itself.",
      owner ? learnBtn : h("a", { class: "btn small", href: "#settings" }, "Open Settings")],
    talk: [`Try ${c.agent_name}, your AI agent`, "Call or chat on your AI agents page, like a customer. It shows up here right after.",
      h("a", { class: "btn small", href: `/c/${c.slug}`, target: "_blank" }, "Try it now")],
    site: ["Put the AI chat on your website", "One line of code, or the WordPress plugin. Your contact forms then send leads here too.",
      h("a", { class: "btn small", href: "#connect/website" }, "Get the code")],
    channels: ["Connect WhatsApp or Facebook", "Copy two values from Meta and press Test. Messages are then answered by the AI day and night.",
      h("a", { class: "btn small", href: "#integrations" }, "Connect")],
    social: ["Turn on social media posts", "The AI writes 3 posts a week from your services. Each one waits for your OK.",
      social.ready && owner ? btn("Turn on in one click", () => act(async () => {
        const o = await api("/api/social/quick", "POST", {});
        if (o.made) location.hash = "#social/waiting";
        return o;
      }, "Social media autopilot is on."), "small primary") : h("a", { class: "btn small", href: social.ready ? "#social/autopilot" : "#integrations" }, social.ready ? "Open" : "Connect a page first")],
    team: ["Invite your team (optional)", "Each person gets their own login.", h("a", { class: "btn small", href: "#team" }, "Invite")],
  };
  const shown = steps.filter((s) => text[s.key]);
  const next = shown.find((s) => !s.done);
  return h("section", { class: "panel", style: "margin-bottom:16px" },
    h("h2", {}, "Get set up in a few minutes", h("a", { href: "#", onclick: (e) => { e.preventDefault(); localStorage.setItem(hideKey, "1"); render(); } }, "Hide this")),
    progress(shown),
    h("div", { class: "steps" }, ...shown.map((s, i) => stepRow(i + 1, s.done, s === next, text[s.key][0], text[s.key][1], s.done ? null : text[s.key][2]))),
    h("p", { class: "muted small", style: "margin:8px 0 0" }, "Stuck on a step? Our team can do it with you on a short call."));
}

function bookingRow(b) {
  return h("div", { class: `item ${b.contact_id ? "link" : ""}`, onclick: () => b.contact_id && (location.hash = `#contact/${b.contact_id}`) },
    h("span", { class: "when" }, b.time_said),
    h("div", { class: "grow" }, h("div", { class: "t" }, b.name || "Someone", b.status !== "booked" ? pill(b.status.replace("_", " "), b.status) : null,
      b.approval === "waiting" && b.status === "booked" ? pill("Waiting for your OK", "follow_up") : null),
      h("div", { class: "s" }, [b.what, b.with].filter(Boolean).join(" with ")), h("div", { class: "m" }, `${b.phone}  ${b.source !== "manual" ? "booked by AI " + b.source : ""}`)));
}

function taskRow(t) {
  return h("div", { class: "item" },
    h("input", { type: "checkbox", style: "width:auto;margin-top:4px", checked: t.status === "done",
      onchange: (e) => act(() => api(`/api/tasks/${t.id}/${e.target.checked ? "done" : "open"}`, "POST"), e.target.checked ? "Done." : "Opened again.") }),
    h("div", { class: "grow" },
      h("div", { class: "t" }, t.title, t.late ? pill("Late", "hot") : null),
      h("div", { class: "m" }, t.contact ? h("a", { href: `#contact/${t.contact_id}` }, t.contact) : null, t.due_at ? `  due ${when(t.due_at)}` : "", `  ${SOURCE[t.source] ? "from " + SOURCE[t.source].toLowerCase() : ""}`)));
}

// ---------------------------------------------------------------- pipeline

PAGES.pipeline = async (v) => {
  const d = await api("/api/pipeline");
  v.title = "Pipeline";
  v.sub = "Drag a card to move it to the next stage.";
  v.actions = [btn(`Add ${W().contact.toLowerCase()}`, () => contactDialog(), "primary")];
  const board = h("div", { class: "board" });
  for (const s of d.stages) {
    const total = s.contacts.reduce((n, c) => n + (c.value || 0), 0);
    const lane = h("div", { class: "lane", "data-stage": s.key },
      h("h3", {}, h("span", {}, `${s.label}  ${s.contacts.length}`), h("span", {}, money(total))),
      ...s.contacts.map((c) => h("div", { class: "deal", draggable: "true", "data-id": c.id,
        ondragstart: (e) => e.dataTransfer.setData("text/plain", String(c.id)), onclick: () => (location.hash = `#contact/${c.id}`) },
      h("b", {}, c.name || c.phone), h("div", { class: "s" }, c.interest || ""),
      h("div", { class: "m" }, leadPill(c.lead_status), h("span", {}, money(c.value) || ago(c.last_activity_at))))));
    lane.addEventListener("dragover", (e) => { e.preventDefault(); lane.classList.add("over"); });
    lane.addEventListener("dragleave", () => lane.classList.remove("over"));
    lane.addEventListener("drop", (e) => {
      e.preventDefault();
      lane.classList.remove("over");
      const id = e.dataTransfer.getData("text/plain");
      if (id) act(() => api(`/api/contacts/${id}`, "PATCH", { stage: s.key }), `Moved to ${s.label}.`);
    });
    board.append(lane);
  }
  v.body = [board];
};

// ---------------------------------------------------------------- contacts

PAGES.contacts = async (v) => {
  const w = W();
  const q = new URLSearchParams(location.hash.split("?")[1] || "");
  const params = new URLSearchParams({ q: q.get("q") || "", stage: q.get("stage") || "", lead: q.get("lead") || "", source: q.get("source") || "", page: q.get("page") || "1" });
  const d = await api(`/api/contacts?${params}`);
  v.title = w.contacts;
  v.sub = `${d.total} in all`;
  v.actions = [h("a", { class: "btn", href: "/api/contacts.csv" }, "Export"), btn("Import", importDialog), btn(`Add ${w.contact.toLowerCase()}`, () => contactDialog(), "primary")];
  const go = (k, val) => { params.set(k, val); params.set("page", "1"); location.hash = `#contacts?${params}`; };
  const search = input("q", params.get("q"), { placeholder: "Search name, phone, email", type: "search" });
  search.addEventListener("change", () => go("q", search.value));
  const filters = h("div", { class: "filters" }, search,
    select("stage", [["", "All stages"], ...stages().map((s) => [s.key, s.label])], params.get("stage")),
    select("lead", [["", "Hot, follow up, cold"], ["hot", "Hot"], ["follow_up", "Follow up"], ["cold", "Cold"]], params.get("lead")),
    select("source", [["", "Any source"], ...Object.entries(SOURCE)], params.get("source")));
  filters.querySelectorAll("select").forEach((s) => s.addEventListener("change", () => go(s.name, s.value)));
  const rows = d.contacts.map((c) => h("tr", { class: "link", onclick: () => (location.hash = `#contact/${c.id}`) },
    h("td", {}, h("b", {}, c.name || "No name"), h("div", { class: "muted small" }, c.phone)),
    h("td", { class: "soft" }, c.interest),
    h("td", {}, stageLabel(c.stage)), h("td", {}, leadPill(c.lead_status)), h("td", { class: "nowrap" }, money(c.value)),
    h("td", { class: "soft small" }, SOURCE[c.source] || c.source), h("td", { class: "muted small nowrap" }, ago(c.last_activity_at))));
  const pages = d.pages > 1 ? h("div", { class: "row-btns", style: "margin-top:12px" },
    btn("Previous", () => go("page", Math.max(1, d.page - 1)), "small"), h("span", { class: "muted small" }, `Page ${d.page} of ${d.pages}`),
    btn("Next", () => go("page", Math.min(d.pages, d.page + 1)), "small")) : null;
  v.body = [filters, h("div", { class: "card tablewrap" }, rows.length ? h("table", { class: "t" },
    h("thead", {}, h("tr", {}, ...["Name", "Wants", "Stage", "Lead", "Value", "Came from", "Last"].map((x) => h("th", {}, x)))),
    h("tbody", {}, ...rows)) : h("div", { class: "blank" }, "No one matches.")), pages];
};

function contactDialog(c = null) {
  const w = W();
  const fields = S.me.company.contact_fields;
  dialog(c ? `Edit ${c.name || w.contact.toLowerCase()}` : `Add a ${w.contact.toLowerCase()}`, [
    h("div", { class: "grid2" }, field("Name", input("name", c?.name, { required: !c })), field("Phone", input("phone", c?.phone, { placeholder: "050 123 4567" }))),
    h("div", { class: "grid2" }, field("Email", input("email", c?.email, { type: "email" })), field(`Value (${S.me.company.currency})`, input("value", c?.value || "", { type: "number", min: 0 }))),
    field("What they want", input("interest", c?.interest)),
    h("div", { class: "grid2" }, field("Stage", select("stage", stages().map((s) => [s.key, s.label]), c?.stage || stages()[0].key)),
      field("Lead", select("lead_status", [["", "Not marked"], ["hot", "Hot"], ["follow_up", "Follow up"], ["cold", "Cold"]], c?.lead_status))),
    h("div", { class: "grid2" }, ...fields.map((f) => field(f.label, input(`d_${f.key}`, c?.details?.[f.key], { placeholder: f.hint || "" })))),
    field("Notes", h("textarea", { name: "notes" }, c?.notes || "")),
    c ? h("label", { class: "check" }, h("input", { type: "checkbox", name: "do_not_call", checked: c.do_not_call }), "Do not call (they asked not to be called)") : null,
    c ? h("label", { class: "check" }, h("input", { type: "checkbox", name: "no_marketing", checked: c.no_marketing }), "No offers or follow-up messages (they wrote STOP)") : null,
  ], async (val) => {
    const details = {};
    for (const f of fields) if (val[`d_${f.key}`]) details[f.key] = val[`d_${f.key}`];
    const body = { name: val.name, phone: val.phone, email: val.email, interest: val.interest, notes: val.notes, stage: val.stage,
      lead_status: val.lead_status, value: Number(val.value || 0), details };
    if (c) {
      body.do_not_call = !!val.do_not_call;
      body.no_marketing = !!val.no_marketing;
      await api(`/api/contacts/${c.id}`, "PATCH", body);
      flash("Saved.");
      await render();
    } else {
      const out = await api("/api/contacts", "POST", body);
      flash("Added.");
      location.hash = `#contact/${out.id}`;
    }
  });
}

function importDialog() {
  const file = h("input", { type: "file", accept: ".csv,text/csv" });
  const text = h("textarea", { name: "csv", placeholder: "name,phone,email,interest\nAhmed,0501234567,,2 bed in Marina" });
  file.addEventListener("change", async () => { if (file.files[0]) text.value = await file.files[0].text(); });
  dialog(`Import ${W().contacts.toLowerCase()}`, [
    h("p", { class: "soft small", style: "margin:0" }, "A CSV file with a header row. Columns used: name, phone, email, interest, and any field name shown on a contact. People already here (same phone) are updated, not doubled."),
    file, text,
  ], async (val) => {
    const out = await api("/api/contacts/import", "POST", { csv: val.csv });
    flash(`${out.added} added, ${out.updated} updated, ${out.skipped} skipped.`);
    await render();
  }, "Import");
}

// ---------------------------------------------------------------- one contact

PAGES.contact = async (v, id) => {
  const d = await api(`/api/contacts/${id}`);
  const c = d.contact, w = W();
  v.title = c.name || c.phone || w.contact;
  v.sub = [c.phone, c.email, `${w.contact} since ${when(c.created_at, false)}`].filter(Boolean).join("  ");
  v.actions = [
    btn("AI call", () => callDialog(c, d), d.can_call ? "primary" : ""),
    c.phone ? h("a", { class: "btn", href: waLink(c.phone), target: "_blank", rel: "noopener" }, "WhatsApp") : null,
    btn(`Book ${w.booking.toLowerCase()}`, () => bookingDialog({ name: c.name, phone: c.phone, what: c.interest })),
    btn("Edit", () => contactDialog(c)),
  ].filter(Boolean);
  const kv = (k, val) => val ? h("div", { class: "kv" }, h("span", {}, k), h("span", {}, val)) : null;
  const stageSel = select("stage", stages().map((s) => [s.key, s.label]), c.stage);
  stageSel.addEventListener("change", () => act(() => api(`/api/contacts/${c.id}`, "PATCH", { stage: stageSel.value }), "Stage changed."));
  const leadSel = select("lead", [["", "Not marked"], ["hot", "Hot"], ["follow_up", "Follow up"], ["cold", "Cold"]], c.lead_status);
  leadSel.addEventListener("change", () => act(() => api(`/api/contacts/${c.id}`, "PATCH", { lead_status: leadSel.value }), "Saved."));
  const ownerSel = select("owner", [["0", "Nobody"], ...d.team.map((t) => [t.id, t.name])], c.owner_id || 0);
  ownerSel.addEventListener("change", () => act(() => api(`/api/contacts/${c.id}`, "PATCH", { owner_id: Number(ownerSel.value) }), "Saved."));
  const note = h("textarea", { placeholder: "Add a note for the team", style: "min-height:60px" });
  const facts = panel("Details", h("div", { class: "facts" },
    field("Stage", stageSel), h("div", { class: "grid2" }, field("Lead", leadSel), field("Looked after by", ownerSel)),
    kv("Wants", c.interest), kv("Value", money(c.value)), kv("Came from", SOURCE[c.source] || c.source),
    ...S.me.company.contact_fields.map((f) => kv(f.label, c.details[f.key])),
    kv("Came from the ad", c.ad), kv("Visits", c.visits || ""), kv("Their rating", c.rating ? `${c.rating} / 5` : ""),
    h("div", { class: "row-btns", style: "justify-content:flex-start" },
      c.do_not_call ? pill("Do not call", "hot") : null, c.no_marketing ? pill("No offers or follow-ups", "hot") : null,
      c.followups_running ? pill("Follow-ups running", "brand") : null),
    c.notes ? h("div", { class: "soft small", style: "white-space:pre-wrap" }, c.notes) : null,
    note, h("div", { class: "row-btns" },
      btn("Add note", () => note.value.trim() && act(() => api(`/api/contacts/${c.id}/notes`, "POST", { text: note.value }), "Note added."), "small"),
      btn("Add follow-up", () => taskDialog(c), "small"),
      S.me.user.role !== "staff" ? btn("Delete", () => confirm(`Delete ${c.name || "this contact"} and their history?`) &&
        act(async () => { await api(`/api/contacts/${c.id}`, "DELETE"); location.hash = "#contacts"; }, "Deleted."), "small danger") : null)));
  const left = h("div", { class: "stack" }, facts,
    panel("Follow-ups", d.tasks.map(taskRow)),
    panel(w.bookings, d.bookings.map((b) => h("div", { class: "item" },
      h("span", { class: "when" }, b.time_said), h("div", { class: "grow" }, h("div", { class: "t" }, b.day_said, pill(b.status.replace("_", " "), b.status)),
        h("div", { class: "s" }, [b.what, b.with].filter(Boolean).join(" with ")))))));
  const right = h("div", { class: "stack" },
    d.calls.length ? panel("Calls", d.calls.map(callRow)) : null,
    d.conversations.length ? panel("Chats", d.conversations.map((x) => h("div", { class: "item link", onclick: () => (location.hash = `#inbox/${x.id}`) },
      h("span", { class: "dot" }, icon("chat")), h("div", { class: "grow" }, h("div", { class: "t" }, x.channel_name || x.channel))))) : null,
    panel("Timeline", h("div", { class: "list timeline" }, ...(d.timeline.length ? d.timeline.map((a) => h("div", { class: "item" },
      h("span", { class: "dot" }, icon(KIND_ICON[a.kind] || "note")), h("div", { class: "grow" }, h("div", { class: "s", style: "white-space:pre-wrap" }, a.text)),
      h("span", { class: "m nowrap" }, ago(a.at)))) : [h("div", { class: "blank" }, "Nothing yet.")]))));
  v.body = [h("div", { class: "person" }, left, right)];
};

function callDialog(c, d) {
  if (!d.can_call) return flash(d.call_problem, true);
  const w = W();
  const presets = [
    `Follow up on their enquiry about ${c.interest || "what they asked"} and book a ${w.booking.toLowerCase()} if they want one.`,
    `Confirm their ${w.booking.toLowerCase()} and answer any questions.`,
    "They did not answer our messages: check if they are still interested, and save what they want now.",
  ];
  const purpose = h("textarea", { name: "purpose", required: true }, presets[0]);
  dialog(`AI call to ${c.name || c.phone}`, [
    h("p", { class: "soft small", style: "margin:0" }, `${S.me.company.agent_name} calls ${c.phone} now. Tell the agent why it is calling. The summary and lead mark land on this page after the call.`),
    h("div", { class: "times" }, ...presets.map((p, i) => h("button", { type: "button", onclick: () => (purpose.value = p) }, ["Follow up", "Confirm", "Check interest"][i]))),
    field("Why the agent is calling", purpose),
  ], async (val) => {
    await api(`/api/contacts/${c.id}/call`, "POST", { purpose: val.purpose });
    flash("Calling now.");
    await render();
  }, "Call now");
}

function callRow(c) {
  const head = h("div", { class: "t" }, c.caller_name || c.caller_phone || c.from || (c.direction === "web" ? "Web caller" : "Caller"),
    c.lead_status ? leadPill(c.lead_status) : pill(c.ended ? "Reading the call..." : "On the call"), c.booked ? pill(`${W().booking} booked`, "ok") : null,
    pill({ inbound: "Called in", outbound: "AI called them", web: "Web call" }[c.direction] || c.direction, "brand"));
  const extra = [];
  if (c.transcript) extra.push(h("details", {}, h("summary", { class: "small" }, "Read the call"), h("div", { class: "soft small", style: "white-space:pre-wrap;margin-top:6px" }, c.transcript)));
  if (c.recording_url) extra.push(h("audio", { controls: true, preload: "none", src: c.recording_url, style: "width:100%;margin-top:6px" }));
  return h("div", { class: "item" }, h("span", { class: "dot" }, icon("phone")),
    h("div", { class: "grow" }, head,
      c.purpose ? h("div", { class: "m" }, `Purpose: ${c.purpose}`) : null,
      h("div", { class: "s" }, c.summary || c.reason || ""),
      c.next_step ? h("div", { class: "s" }, h("b", {}, "Next: "), c.next_step) : null,
      h("div", { class: "m" }, [when(c.started_at), length(c.duration_sec)].filter(Boolean).join("  "),
        c.contact_id ? h("a", { href: `#contact/${c.contact_id}`, style: "margin-left:8px" }, "Open contact") : null),
      ...extra));
}

// ---------------------------------------------------------------- inbox

PAGES.inbox = async (v, id) => {
  const d = await api("/api/inbox");
  v.title = "Inbox";
  v.sub = "Website chat, WhatsApp, Messenger and Instagram in one place. The AI answers until a person replies.";
  const openId = Number(id) || d.conversations[0]?.id;
  const list = h("div", { class: "threads" }, ...(d.conversations.length ? d.conversations.map((x) =>
    h("div", { class: `thread ${x.id === openId ? "on" : ""}`, onclick: () => (location.hash = `#inbox/${x.id}`) },
      h("div", { class: "t" }, h("span", {}, x.name), x.unread ? h("span", { class: "u" }, x.unread) : h("span", { class: "muted small" }, ago(x.at))),
      h("div", { class: "s" }, x.last),
      h("div", { class: "row-btns" }, pill(x.channel_name, x.channel === "whatsapp" ? "ok" : "brand"), x.ai_on ? pill("AI answering") : pill("Person answering", "follow_up"))))
    : [h("div", { class: "blank" }, d.whatsapp ? "No chats yet." : "No chats yet. Add the chat code to the website, or connect WhatsApp in Settings.")]));
  const talk = h("div", { class: "talk" });
  v.body = [h("div", { class: "card inbox" }, list, talk)];
  if (openId) await drawThread(talk, openId);
  S.poll = setInterval(async () => { if (openId && !document.hidden) await drawThread(talk, openId, true); }, 8000);
};

async function drawThread(talk, id, quiet = false) {
  const keep = talk.querySelector("textarea")?.value || "";
  const d = await api(`/api/inbox/${id}`);
  const x = d.conversation;
  const msgs = h("div", { class: "msgs" }, ...d.messages.map((m) => h("div", { class: `bubble ${m.role}` }, m.text,
    h("small", {}, `${{ customer: x.name, ai: "AI", staff: "Team", note: "Note" }[m.role]}  ${when(m.at)}${m.status === "failed" ? "  not delivered" : ""}`))));
  const box = h("textarea", { name: "text", placeholder: x.can_write ? "Write a reply. The AI stops answering this chat." : "You can reply only within 24 hours of their last message.", disabled: !x.can_write });
  box.value = keep;
  const form = h("form", {}, box, h("button", { type: "submit", class: "btn primary", disabled: !x.can_write }, "Send"));
  form.onsubmit = async (e) => {
    e.preventDefault();
    if (!box.value.trim()) return;
    try {
      await api(`/api/inbox/${id}/send`, "POST", { text: box.value });
      box.value = "";
      await drawThread(talk, id);
    } catch (err) { flash(err.message, true); }
  };
  talk.replaceChildren(
    h("div", { class: "head" }, h("div", {}, h("b", {}, x.name), " ", pill(x.channel_name, "brand")),
      h("div", { class: "row-btns" },
        x.contact_id ? h("a", { class: "btn small", href: `#contact/${x.contact_id}` }, "Open contact") : null,
        x.ai_on ? btn("Take over", () => act(() => api(`/api/inbox/${id}/ai`, "POST", { on: false }), "You are answering now."), "small")
          : btn("Hand back to AI", () => act(() => api(`/api/inbox/${id}/ai`, "POST", { on: true }), "The AI answers again."), "small"))),
    msgs, form);
  msgs.scrollTop = msgs.scrollHeight;
  if (!quiet) box.focus();
}

// ---------------------------------------------------------------- calls

PAGES.calls = async (v, lead = "") => {
  const d = await api(`/api/calls${lead ? `?lead=${lead}` : ""}`);
  v.title = "AI calls";
  v.sub = "Every call the AI agent took or made, with a summary, a lead mark and the next step.";
  const tab = (k, label) => h("button", { class: (lead || "") === k ? "on" : "", onclick: () => (location.hash = k ? `#calls/${k}` : "#calls") }, `${label} ${d.counts[k || "all"] ?? 0}`);
  v.body = [h("div", { class: "tabs" }, tab("", "All"), tab("hot", "Hot"), tab("follow_up", "Follow up"), tab("cold", "Cold")),
    h("div", { class: "panel" }, ...(d.calls.length ? d.calls.map(callRow) : [h("div", { class: "blank" }, "No calls yet. Talk to the agent on the AI agents page to see one here.")]))];
};

// ---------------------------------------------------------------- calendar

PAGES.calendar = async (v, start = "") => {
  const d = await api(`/api/calendar${start ? `?start=${start}` : ""}`);
  const w = W();
  v.title = w.bookings;
  v.sub = d.label;
  v.actions = [btn("Previous week", () => (location.hash = `#calendar/${d.previous}`)), btn("This week", () => (location.hash = "#calendar")),
    btn("Next week", () => (location.hash = `#calendar/${d.next}`)), btn(`Book a ${w.booking.toLowerCase()}`, () => bookingDialog(), "primary")];
  v.body = [h("div", { class: "week" }, ...d.days.map((day) => h("div", { class: `day ${day.today ? "today" : ""}` },
    h("h3", {}, h("span", {}, `${day.name} ${day.number}`), h("span", {}, day.bookings.length || "")),
    h("div", { class: "hrs" }, day.open.length ? day.open.join(", ") : "Closed"),
    ...day.bookings.map((b) => h("div", { class: `slot ${b.status}`, onclick: () => bookingActions(b) },
      h("b", {}, `${b.end_day ? "Rental" : b.time_said}  ${b.name}`), h("span", {}, [b.what, b.with].filter(Boolean).join(" with ")))))))];
};

const TOLD = { whatsapp: "sent on WhatsApp", chat: "written in their website chat. If they have left the page, call them", task: "not sent (no WhatsApp, no chat), so it is a follow-up for you" };
const answerRequest = (b, yes) => act(async () => {
  const r = await api(`/api/bookings/${b.id}/approve/${yes ? "yes" : "no"}`, "POST");
  if ($("dialog").open) $("dialog").close();
  flash(`${yes ? "Confirmed" : "Marked not available"}. The answer was ${TOLD[r.told] || "saved"}.`);
});

function waitRow(b) {
  return h("div", { class: "item" },
    h("div", { class: "grow link", onclick: () => b.contact_id && (location.hash = `#contact/${b.contact_id}`) },
      h("div", { class: "t" }, b.name || "Someone", " ", pill(`asked by AI ${b.source}`)),
      h("div", { class: "s" }, [b.what, b.with].filter(Boolean).join(" with ")),
      h("div", { class: "m" }, `${b.day_said} at ${b.time_said}  ${b.phone}`)),
    h("div", { class: "row-btns" }, btn("Confirmed", () => answerRequest(b, true), "primary"), btn("Not available", () => answerRequest(b, false), "danger")));
}

function bookingActions(b) {
  const go = (to, words) => act(async () => { await api(`/api/bookings/${b.id}/${to}`, "POST"); $("dialog").close(); }, words);
  dialog(`${b.name}, ${b.day_said} at ${b.time_said}`, [
    h("p", { class: "soft", style: "margin:0" }, [b.what, b.with].filter(Boolean).join(" with "), h("br"), b.phone, "  ", pill(b.status.replace("_", " "), b.status),
      b.deposit ? pill(b.deposit === "paid" ? "Deposit paid" : "Deposit asked", b.deposit === "paid" ? "ok" : "follow_up") : null,
      b.approval === "waiting" && b.status === "booked" ? pill("Waiting for your OK", "follow_up") : null),
    b.approval === "waiting" && b.status === "booked" ? h("div", { class: "row-btns", style: "justify-content:flex-start" },
      btn("Confirmed", () => answerRequest(b, true), "primary"), btn("Not available", () => answerRequest(b, false), "danger"),
      h("small", { class: "muted" }, `${S.me.company.agent_name} tells the customer your answer.`)) : null,
    h("div", { class: "row-btns", style: "justify-content:flex-start" },
      b.receipt ? h("a", { class: "btn", href: b.receipt, target: "_blank", rel: "noopener" }, b.deposit === "paid" ? "Receipt" : "Summary to print") : null,
      b.receipt && b.contact_id ? btn(b.deposit === "paid" ? "Send receipt" : "Send summary", async () => {
        try { const r = await api(`/api/bookings/${b.id}/receipt/send`, "POST"); flash(`Sent (${r.told}).`); } catch (e) { flash(e.message, true); }
      }) : null,
      b.receipt ? btn("Copy link", () => copy(location.origin + b.receipt, "Link copied.")) : null,
      b.contact_id ? h("a", { class: "btn", href: `#contact/${b.contact_id}`, onclick: () => $("dialog").close() }, "Open contact") : null,
      b.phone ? h("a", { class: "btn", href: waLink(b.phone), target: "_blank" }, "WhatsApp") : null,
      btn("Mark done", () => go("done", "Marked done."), ""), btn("No-show", () => go("no_show", "Marked no-show.")),
      b.deposit !== "paid" ? btn("Deposit paid", () => go("deposit/paid", "Deposit marked paid.")) : btn("Deposit not paid", () => go("deposit/none", "Saved.")),
      b.status === "booked" ? btn("Cancel it", () => go("cancelled", "Cancelled."), "danger") : btn("Book again", () => go("booked", "Booked again."))),
  ], null);
}

async function bookingDialog(pre = {}) {
  const w = W();
  const [items, cal] = await Promise.all([api("/api/items"), api("/api/calendar")]);
  const today = new Date().toISOString().slice(0, 10);
  const what = h("input", { name: "what", value: pre.what || "", list: "items-list", placeholder: `What the ${w.booking.toLowerCase()} is for` });
  const list = h("datalist", { id: "items-list" }, ...items.items.filter((i) => i.active).map((i) => h("option", { value: i.title })));
  const person = select("person", [["", `Any ${w.resource.toLowerCase()}`], ...cal.people.map((p) => [p, p])], "");
  const day = input("day", pre.day || today, { type: "date", min: today, required: true });
  const time = input("time", "", { type: "hidden" });
  const times = h("div", { class: "times" }, h("span", { class: "muted small" }, "Pick a day to see open times."));
  async function load() {
    times.replaceChildren(h("span", { class: "muted small" }, "Loading..."));
    try {
      const d = await api(`/api/calendar/open?${new URLSearchParams({ day: day.value, what: what.value, person: person.value })}`);
      time.value = "";
      if (!d.times.length) return times.replaceChildren(h("span", { class: "muted small" }, d.problem || "Nothing open that day."));
      times.replaceChildren(...d.times.map((t) => h("button", { type: "button", title: t.with.join(", "),
        onclick: (e) => { times.querySelectorAll("button").forEach((b) => b.classList.remove("on")); e.target.classList.add("on"); time.value = t.time; } }, t.said)));
    } catch (e) { times.replaceChildren(h("span", { class: "muted small" }, e.message)); }
  }
  [day, person, what].forEach((el) => el.addEventListener("change", load));
  dialog(`Book a ${w.booking.toLowerCase()}`, [
    h("div", { class: "grid2" }, field("Name", input("name", pre.name, { required: true })), field("Phone", input("phone", pre.phone, { required: true }))),
    field("For", what), list,
    h("div", { class: "grid2" }, field("Day", day), cal.people.length ? field(w.resource, person) : h("span")),
    field("Time", times), time,
  ], async (val) => {
    if (!val.time) throw new Error("Pick a time.");
    const out = await api("/api/bookings", "POST", val);
    flash(out.say);
    await render();
  }, "Book");
  load();
}

// ---------------------------------------------------------------- follow-ups

PAGES.tasks = async (v) => {
  const d = await api("/api/tasks");
  v.title = "Follow-ups";
  v.sub = "Call-backs and next steps, from the AI agents and from the team.";
  v.actions = [btn("Add follow-up", () => taskDialog(), "primary")];
  v.body = [h("div", { class: "cols" }, panel(`To do (${d.open.length})`, d.open.map(taskRow)), panel("Done lately", d.done.map(taskRow)))];
};

function taskDialog(c = null) {
  dialog(c ? `Follow-up for ${c.name}` : "Add a follow-up", [
    field("What needs doing", input("title", "", { required: true, placeholder: "Call back about the 2 bed in Marina" })),
    field("When", input("due_at", "", { type: "datetime-local" })),
  ], async (val) => {
    await api("/api/tasks", "POST", { title: val.title, due_at: val.due_at, contact_id: c?.id || null });
    flash("Added.");
    await render();
  });
}

// ---------------------------------------------------------------- catalogue

PAGES.items = async (v) => {
  const d = await api("/api/items");
  const w = W();
  v.title = w.items;
  v.sub = `What the AI agents may offer, with prices. They never mention anything that is not here.`;
  v.actions = [btn(`Add ${w.item.toLowerCase()}`, () => itemDialog(), "primary")];
  const fields = S.me.company.item_fields;
  v.body = [h("div", { class: "card tablewrap" }, d.items.length ? h("table", { class: "t" },
    h("thead", {}, h("tr", {}, h("th", {}, w.item), h("th", {}, "Price"), h("th", {}, "Details"), h("th", {}, ""))),
    h("tbody", {}, ...d.items.map((i) => h("tr", { class: "link", onclick: () => itemDialog(i) },
      h("td", {}, h("b", {}, i.title), h("div", { class: "muted small" }, [i.category, i.minutes ? `${i.minutes} min` : ""].filter(Boolean).join("  "))),
      h("td", { class: "nowrap" }, i.price ? `${i.price_note === "from" ? "from " : ""}${money(i.price)}${i.price_note && i.price_note !== "from" ? " " + i.price_note : ""}` : "On request"),
      h("td", { class: "soft small" }, fields.map((f) => i.details[f.key] ? `${f.label}: ${i.details[f.key]}` : "").filter(Boolean).join("  ")),
      h("td", {}, i.active ? "" : pill("Hidden")))))) : h("div", { class: "blank" }, `No ${w.items.toLowerCase()} yet. Add them so the AI can answer about them.`))];
};

function itemDialog(i = null) {
  const w = W();
  const fields = S.me.company.item_fields;
  dialog(i ? `Edit ${i.title}` : `Add a ${w.item.toLowerCase()}`, [
    field("Title", input("title", i?.title, { required: true })),
    h("div", { class: "grid3" }, field(`Price (${S.me.company.currency})`, input("price", i?.price || "", { type: "number", min: 0 })),
      field("Price note", select("price_note", [["", "Fixed"], ["from", "From"], ["per year", "Per year"], ["per month", "Per month"], ["per day", "Per day"], ["per session", "Per session"]], i?.price_note)),
      field("Category", input("category", i?.category))),
    field("Booking length (minutes)", input("minutes", i?.minutes || "", { type: "number", min: 0, max: 1440 }), "How long a booking for it takes. Empty = the normal length."),
    field("Invite them back after (days)", input("recall_days", i?.recall_days || "", { type: "number", min: 0, max: 3650 }),
      "After a visit for this, a WhatsApp message invites them back by itself. Empty = never. Example: 180 for a dental check-up, 28 for a facial."),
    h("div", { class: "grid2" }, ...fields.map((f) => field(f.label, input(`d_${f.key}`, i?.details?.[f.key], { placeholder: f.hint || "" })))),
    h("label", { class: "check" }, h("input", { type: "checkbox", name: "active", checked: i ? i.active : true }), "Show it (the AI may offer it)"),
    i ? btn("Who is waiting for this?", () => matchesDialog(i)) : null,
    i ? btn("Delete", () => confirm("Delete it?") && act(async () => { await api(`/api/items/${i.id}`, "DELETE"); $("dialog").close(); }, "Deleted."), "danger") : null,
  ], async (val) => {
    const details = {};
    for (const f of fields) if (val[`d_${f.key}`]) details[f.key] = val[`d_${f.key}`];
    const body = { title: val.title, price: Number(val.price || 0), price_note: val.price_note, category: val.category, minutes: Number(val.minutes || 0), recall_days: Number(val.recall_days || 0), details, active: !!val.active };
    const out = await api(i ? `/api/items/${i.id}` : "/api/items", i ? "PUT" : "POST", body);
    flash(out.matches ? `Saved. It fits ${out.matches} waiting ${w.contacts.toLowerCase()}: see Follow-ups.` : "Saved.");
    await render();
  });
}

async function matchesDialog(i) {
  const d = await api(`/api/items/${i.id}/matches`);
  setTimeout(() => dialog(`Waiting for something like ${i.title}`, [
    d.contacts.length ? h("div", { class: "list" }, ...d.contacts.map((c) => h("div", { class: "item link", onclick: () => { $("dialog").close(); location.hash = `#contact/${c.id}`; } },
      h("div", { class: "grow" }, h("div", { class: "t" }, c.name || c.phone, leadPill(c.lead_status)), h("div", { class: "s" }, c.interest)),
      c.phone ? h("a", { class: "btn small", href: waLink(c.phone, `Hi ${(c.name || "").split(" ")[0]}, we have something new that fits what you asked for: ${i.title}. Shall I send the details?`), target: "_blank", onclick: (e) => e.stopPropagation() }, "WhatsApp") : null)))
      : h("div", { class: "blank" }, "No open lead fits this one yet."),
  ], null), 50);
}

// ---------------------------------------------------------------- reminders

PAGES.reminders = async (v) => {
  const d = await api("/api/reminders");
  v.title = "Reminders";
  v.sub = d.auto ? "Sent by WhatsApp by itself the day before each booking." : "The next 7 days. Send each one on WhatsApp with one click, or connect WhatsApp to send them by themselves.";
  v.body = [panel(`Next 7 days (${d.bookings.length})`, d.bookings.map((b) => h("div", { class: "item" },
    h("span", { class: "when" }, b.time_said),
    h("div", { class: "grow" }, h("div", { class: "t" }, b.name, h("span", { class: "muted small" }, b.day_said), b.reminder_status ? pill(b.reminder_status, b.reminder_status) : pill(d.auto ? "Will be sent" : "Not sent")),
      h("div", { class: "s" }, b.message)),
    h("div", { class: "row-btns" },
      b.phone ? h("a", { class: "btn small", href: waLink(b.phone, b.message), target: "_blank", onclick: () => api(`/api/reminders/${b.id}/sent`, "POST").then(render) }, "Send on WhatsApp") : null,
      btn("Confirmed", () => act(() => api(`/api/reminders/${b.id}/confirmed`, "POST"), "Marked confirmed."), "small")))))];
};

// ---------------------------------------------------------------- team

PAGES.team = async (v) => {
  const d = await api("/api/team");
  v.title = "Team";
  v.sub = "Everyone who can open this dashboard.";
  if (S.me.user.role !== "staff") v.actions = [btn("Add a person", inviteDialog, "primary")];
  v.body = [h("div", { class: "card tablewrap" }, h("table", { class: "t" },
    h("thead", {}, h("tr", {}, ...["Name", "Email", "Role", "Last sign-in", ""].map((x) => h("th", {}, x)))),
    h("tbody", {}, ...d.team.map((u) => h("tr", {}, h("td", {}, u.name || ""), h("td", {}, u.email), h("td", {}, u.role === "owner" ? "Owner" : "Team"),
      h("td", { class: "muted small" }, u.last_login_at ? ago(u.last_login_at) : "Never"),
      h("td", {}, S.me.user.role !== "staff" && u.id !== S.me.user.id ? btn(u.active ? "Switch off" : "Switch on",
        () => act(() => api(`/api/team/${u.id}/active`, "POST", { active: !u.active }), "Saved."), "small") : (u.active ? "" : pill("Off"))))))))];
};

function inviteDialog() {
  dialog("Add a person", [
    h("div", { class: "grid2" }, field("Name", input("name", "", { required: true })), field("Email", input("email", "", { type: "email", required: true }))),
    field("Role", select("role", [["staff", "Team: works with contacts, chats and bookings"], ["owner", "Owner: also settings and team"]], "staff")),
  ], async (val) => {
    const out = await api("/api/team", "POST", val);
    setTimeout(() => dialog("Send them this link", [
      h("p", { class: "soft", style: "margin:0" }, "It signs them in once (valid 7 days). Then they set a password."),
      h("div", { class: "code" }, out.link), btn("Copy link", () => copy(out.link)),
    ], null), 50);
    await render();
  }, "Add");
}

// ---------------------------------------------------------------- settings

PAGES.settings = async (v) => {
  const d = await api("/api/settings");
  const b = d.business, w = W();
  const owner = S.me.user.role !== "staff";
  v.title = "Settings";
  v.sub = "The business, its hours, and what the AI agents know.";
  const hourRows = DAYS.map((name, i) => {
    const spans = (b.hours[String(i)] || []).map(([a, z]) => `${a}-${z}`).join(", ");
    return h("div", { class: "h" }, h("span", {}, name), input(`h${i}`, spans || "closed", { placeholder: "09:00-13:00, 16:00-21:00 or closed" }));
  });
  const form = h("form", { class: "stack" },
    panel("Business", [
      h("div", { class: "grid2" }, field("Name", input("name", b.name, { required: true })), field("City", input("city", b.city))),
      field("Address", input("address", b.address)),
      h("div", { class: "grid3" }, field("Phone", input("phone", b.phone)), field("Email", input("email", b.email)), field("Website", input("website", b.website))),
    ]),
    panel("Opening hours", [h("div", { class: "hours" }, ...hourRows),
      h("div", { class: "grid2", style: "margin-top:10px" }, field(`${w.booking} length (minutes)`, input("slot_minutes", b.slot_minutes, { type: "number", min: 10, max: 240 })),
        field(`${w.resources} (one per line)`, h("textarea", { name: "resources", style: "min-height:70px" }, b.resources.join("\n")), `Who can take a ${w.booking.toLowerCase()}. Empty = one calendar.`))]),
    panel("AI agents", [
      h("div", { class: "grid2" }, field("Agent name", input("agent_name", b.agent_name, { required: true })),
        field("Phone number for AI calls", input("voice_from_number", b.voice_from_number, { placeholder: "+971..." }), "A number bought or connected on the voice platform.")),
      field("Phone greeting", input("greeting", b.greeting, { placeholder: `Thank you for calling ${b.name}, this is ${b.agent_name}. How can I help you today?` })),
      field("What the agents should know", h("textarea", { name: "knowledge", style: "min-height:160px" }, b.knowledge),
        "Facts, prices rules, payment, parking, policies, common questions and answers. The agents use only this, your hours and your list."),
      h("label", { class: "check" }, h("input", { type: "checkbox", name: "ai_chat_on", checked: b.ai_chat_on }), "The AI answers website chats and WhatsApp"),
      h("label", { class: "check" }, h("input", { type: "checkbox", name: "reminders_on", checked: b.reminders_on }), "Send WhatsApp reminders the day before"),
    ]),
    owner ? h("div", { class: "row-btns" }, h("button", { type: "submit", class: "btn primary" }, "Save settings")) : null);
  form.onsubmit = async (e) => {
    e.preventDefault();
    const val = Object.fromEntries(new FormData(form).entries());
    const hours = {};
    for (let i = 0; i < 7; i++) {
      const txt = (val[`h${i}`] || "").trim().toLowerCase();
      if (!txt || txt === "closed") continue;
      hours[String(i)] = txt.split(",").map((s) => s.split("-").map((x) => x.trim())).filter((p) => p.length === 2);
    }
    await act(() => api("/api/settings", "PUT", {
      name: val.name, city: val.city, address: val.address, phone: val.phone, email: val.email, website: val.website, hours,
      slot_minutes: Number(val.slot_minutes || 30), resources: (val.resources || "").split("\n").map((x) => x.trim()).filter(Boolean),
      agent_name: val.agent_name, greeting: val.greeting, knowledge: val.knowledge, ai_chat_on: !!val.ai_chat_on, reminders_on: !!val.reminders_on,
      voice_from_number: val.voice_from_number,
    }), "Saved. The agents use the new details from the next call or chat.");
  };
  const wa = d.whatsapp;
  const waForm = h("form", { class: "stack" },
    h("p", { class: "soft small", style: "margin:0" }, "In Meta Business (WhatsApp Manager, API setup): copy the phone number ID and a permanent access token. Ask the platform admin to add this webhook to the Meta app: ",
      h("span", { class: "code", style: "display:inline-block;padding:2px 6px" }, wa.webhook)),
    h("div", { class: "grid2" }, field("Phone number ID", input("phone_number_id", wa.phone_number_id)),
      field("Access token", input("token", "", { type: "password", placeholder: wa.has_token ? "Saved. Leave empty to keep it." : "" }))),
    h("div", { class: "grid2" }, field("Reminder template name", input("template", wa.template, { placeholder: "booking_reminder" }), "An approved template with 5 values: name, what, day, time, business."),
      field("Template language", input("language", wa.language))),
    owner ? h("div", { class: "row-btns" }, h("button", { type: "submit", class: "btn primary" }, "Save WhatsApp")) : null);
  waForm.onsubmit = async (e) => {
    e.preventDefault();
    const val = Object.fromEntries(new FormData(waForm).entries());
    await act(() => api("/api/settings/whatsapp", "PUT", val), "WhatsApp saved.");
  };
  const m = d.meta;
  const metaForm = h("form", { class: "stack" },
    h("p", { class: "soft small", style: "margin:0" }, "Lead forms from your ads become leads at once; Messenger and Instagram messages land in the Inbox and the AI answers. From Meta Business: the page ID, the Instagram account ID and a page access token. Webhook for the Meta app: ",
      h("span", { class: "code", style: "display:inline-block;padding:2px 6px" }, m.webhook)),
    h("div", { class: "grid2" }, field("Facebook page ID", input("page_id", m.page_id)), field("Instagram account ID", input("ig_id", m.ig_id))),
    field("Page access token", input("token", "", { type: "password", placeholder: m.has_token ? "Saved. Leave empty to keep it." : "" })),
    owner ? h("div", { class: "row-btns" }, h("button", { type: "submit", class: "btn primary" }, "Save Facebook and Instagram")) : null);
  metaForm.onsubmit = async (e) => {
    e.preventDefault();
    await act(() => api("/api/settings/meta", "PUT", Object.fromEntries(new FormData(metaForm).entries())), "Saved.");
  };
  const mb = d.mailbox;
  const boxForm = h("form", { class: "stack" },
    h("p", { class: "soft small", style: "margin:0" }, "Property Finder, Bayut, Dubizzle and other sites send each lead by email. Give the mailbox that gets them: new lead emails are read every few minutes and answered on WhatsApp at once. Use an app password, not your normal one."),
    h("div", { class: "grid2" }, field("Mail server", input("host", mb.host, { placeholder: "imap.gmail.com" })), field("Email address", input("user", mb.user))),
    field("App password", input("password", "", { type: "password", placeholder: mb.has_password ? "Saved. Leave empty to keep it." : "" })),
    owner ? h("div", { class: "row-btns" }, h("button", { type: "submit", class: "btn primary" }, "Test and save mailbox")) : null);
  boxForm.onsubmit = async (e) => {
    e.preventDefault();
    await act(() => api("/api/settings/mailbox", "PUT", Object.fromEntries(new FormData(boxForm).entries())), "Mailbox saved.");
  };
  const siteUrl = input("url", b.website, { placeholder: "https://yourbusiness.ae" });
  const sitePanel = owner ? panel("Fill everything from your website", [
    h("p", { class: "soft small", style: "margin:0 0 8px" }, `The AI reads your website and fills your ${w.items.toLowerCase()}, prices, hours and facts. Check them after.`),
    siteUrl, h("div", { class: "row-btns", style: "margin-top:8px" }, btn("Read my website", async (e) => {
      if (!confirm(`Replace the ${w.items.toLowerCase()} list with what is on the website?`)) return;
      e.target.disabled = true;
      e.target.textContent = tr("Reading... about a minute");
      await act(async () => { const o = await api("/api/settings/website", "POST", { url: siteUrl.value }); flash(`${o.items ?? 0} ${w.items.toLowerCase()} read from the website.`); });
    }, "small"))]) : null;
  v.body = [h("div", { class: "cols" }, form, h("div", { class: "stack" },
    sitePanel,
    panel("Channels", d.channels.map((c) => h("div", { class: "item" }, pill(c.on ? "On" : "Off", c.on ? "ok" : ""),
      h("div", { class: "grow" }, h("div", { class: "t" }, c.name), h("div", { class: "m" }, c.note))))),
    panel("Put the AI on your website", [
      h("p", { class: "soft small", style: "margin:0 0 8px" }, "Paste this before </body> on every page. A chat bubble appears; the AI answers and every chat lands in the Inbox."),
      h("div", { class: "code" }, d.links.widget), h("div", { class: "row-btns", style: "margin-top:8px" }, btn("Copy code", () => copy(d.links.widget), "small"),
        h("a", { class: "btn small", href: d.links.page, target: "_blank" }, "Open the AI agents page"), btn("Copy page link", () => copy(d.links.page), "small"))]),
    panel("WhatsApp", waForm),
    panel("Facebook and Instagram", metaForm),
    panel("Leads from portals by email", boxForm),
    panel("Leads from your own website form", [
      h("p", { class: "soft small", style: "margin:0 0 8px" }, "Send your form to this address (JSON: name, phone, email, message). Each lead is answered on WhatsApp at once and followed up."),
      h("div", { class: "code" }, d.lead_webhook), h("div", { class: "row-btns", style: "margin-top:8px" }, btn("Copy address", () => copy(d.lead_webhook), "small"))]),
    panel("Bookings in your phone calendar", [
      h("p", { class: "soft small", style: "margin:0 0 8px" }, "Add this address in Google Calendar (Other calendars, From URL), Apple Calendar or Outlook. Every booking shows there. Keep the address private."),
      h("div", { class: "code" }, d.calendar_feed), h("div", { class: "row-btns", style: "margin-top:8px" }, btn("Copy address", () => copy(d.calendar_feed), "small"))])))];
};

// ---------------------------------------------------------------- platform admin

PAGES.admin = async (v) => {
  const d = await api("/admin/companies");
  v.title = "Companies";
  v.sub = `${d.companies.length} in all, ${d.companies.filter((c) => c.is_demo).length} demos`;
  v.actions = [btn("Make a demo", () => companyDialog(d.niches, true, d.panels), "primary"), btn("Add a real company", () => companyDialog(d.niches, false, d.panels))];
  const open = (c) => act(async () => { await api(`/admin/companies/${c.id}/open`, "POST"); await load(); location.hash = "#overview"; });
  v.body = [h("div", { class: "card tablewrap" }, d.companies.length ? h("table", { class: "t" },
    h("thead", {}, h("tr", {}, ...["Company", "Niche", "Owner", "Used", ""].map((x) => h("th", {}, x)))),
    h("tbody", {}, ...d.companies.map((c) => h("tr", {},
      h("td", {}, h("b", {}, c.name), " ", c.is_demo ? pill("Demo", "follow_up") : pill("Live", "ok"), c.active ? null : pill("Off"),
        h("div", { class: "muted small" }, `${c.city}  made ${when(c.created_at, false)}`)),
      h("td", {}, c.niche, h("div", { class: "muted small" }, `${c.plan}${c.paid_until ? " until " + c.paid_until : ""}`)),
      h("td", { class: "small" }, c.prospect_email || c.owner, c.is_demo ? h("div", { class: "muted" }, c.demo_opened ? `Opened the demo ${c.demo_opened}x` : "Not opened yet") : null),
      h("td", { class: "small soft" }, `${c.contacts} contacts, ${c.calls} calls, ${c.chats} chats`),
      h("td", {}, h("div", { class: "row-btns" },
        btn("Open", () => open(c), "small"),
        btn("Train", () => trainDialog(c, d.panels), "small"),
        btn("New link", () => act(async () => { const o = await api(`/admin/companies/${c.id}/link`, "POST"); sendDialog(c.name, o.link, c.page); }), "small"),
        btn("Plan", () => planDialog(c, d.plans), "small"),
        btn(c.active ? "Switch off" : "Switch on", () => act(() => api(`/admin/companies/${c.id}/active`, "POST", { active: !c.active }), "Saved."), "small"),
        c.is_demo ? btn("Delete", () => confirm(`Delete the demo ${c.name}?`) && act(() => api(`/admin/companies/${c.id}`, "DELETE"), "Deleted."), "small danger") : null))))))
    : h("div", { class: "blank" }, "No companies yet. Make a demo for a prospect."))];
};

// The one prompt about the business, and the parts of the product the prospect sees.
function trainFields(panels, brief = "", picked = []) {
  const all = !picked.length;
  return [
    field("About this business: one prompt", h("textarea", { name: "brief", rows: 7, maxlength: 6000,
      placeholder: "Example: We rent yachts in Abu Dhabi. Prices from AED 550 per hour. We take a 50% deposit. Never confirm a booking, say the team will check and confirm. Ask people, date, time, hours." }, brief),
      "The call agent and the chatbot both follow this. Write prices, rules and the questions to ask."),
    h("div", { class: "f" }, "What they see",
      h("div", { class: "checks" }, ...panels.map((p) => h("label", { class: "check" },
        h("input", { type: "checkbox", name: "panel", value: p.key, checked: all || picked.includes(p.key) }), p.label))),
      h("small", {}, "Untick what they did not ask for. It disappears from their menu and their AI page.")),
  ];
}
const pickedPanels = (form) => [...form.querySelectorAll('input[name="panel"]:checked')].map((x) => x.value);

function trainDialog(c, panels) {
  dialog(`Train the agents: ${c.name}`, [
    field("AI agent name", input("agent_name", c.agent_name)),
    ...trainFields(panels, c.brief, c.panels),
  ], async (val, form) => {
    await api(`/admin/companies/${c.id}/train`, "PUT", { brief: val.brief || "", agent_name: val.agent_name || "", panels: pickedPanels(form) });
    flash("Saved. The agents use it from the next message and the next call.");
    await render();
  });
}

function companyDialog(niches, isDemo, panels = []) {
  dialog(isDemo ? "Make a demo for a prospect" : "Add a real company", [
    isDemo ? h("p", { class: "soft small", style: "margin:0" }, "Their own dashboard with sample data, their name, and AI agents that answer as their business. You get a link to send them.") : null,
    h("div", { class: "grid2" }, field("Business name", input("name", "", { required: true })), field("Niche", select("niche", niches.map((n) => [n.key, n.label]), niches[0].key))),
    h("div", { class: "grid2" }, field("City", input("city", "Dubai")), field("AI agent name", input("agent_name", "Sara"))),
    h("div", { class: "grid2" }, field("Their phone", input("phone", "")), field("Their website", input("website", ""))),
    h("label", { class: "check" }, h("input", { type: "checkbox", name: "read_site", checked: isDemo }), "Read their website: use their real services, prices and hours (takes about a minute)"),
    h("div", { class: "grid2" }, field("Contact person", input("owner_name", "")), field("Their email", input("owner_email", "", { type: "email", required: !isDemo }), isDemo ? "Optional for a demo." : "They sign in with it.")),
    ...(panels.length ? trainFields(panels) : []),
  ], async (val, form) => {
    const out = await api("/admin/companies", "POST", { ...val, demo: isDemo, read_site: !!val.read_site, panels: pickedPanels(form) });
    if (out.site?.error) flash(`The website could not be read (${out.site.error}). The demo has sample data.`, true);
    setTimeout(() => sendDialog(val.name, out.link, out.page, isDemo), 50);
    await render();
  }, isDemo ? "Make the demo" : "Add");
}

function planDialog(c, plans) {
  dialog(`Plan for ${c.name}`, [
    h("p", { class: "soft small", style: "margin:0" }, "Set this after they pay. When the paid-until day passes, the AI agents stop until it is renewed. A paid plan also turns a demo into a real company."),
    h("div", { class: "grid2" }, field("Plan", select("plan", plans.map((p) => [p.key, p.price ? `${p.label}: AED ${p.price} a month` : p.label]), c.plan_set)),
      field("Paid until", input("paid_until", c.paid_until || "", { type: "date" }), "Empty = no end date.")),
  ], async (val) => { await api(`/admin/companies/${c.id}/plan`, "POST", val); flash("Plan saved."); await render(); });
}

function sendDialog(name, link, page, isDemo = true) {
  const text = isDemo
    ? `Hi, I made a private demo for ${name}: an AI receptionist that answers your calls, WhatsApp and website chat, books appointments, and puts every lead in one dashboard.\n\nTalk to it here: ${page}\nYour dashboard (no password needed): ${link}\n\nTry it and tell me what you think.`
    : `Your ${name} dashboard is ready. Open this link to sign in (valid 7 days), then set a password: ${link}`;
  dialog("Send this to them", [
    field("Dashboard link (signs them in)", h("div", { class: "code" }, link)),
    page ? field("AI agents page (to talk to the agent)", h("div", { class: "code" }, page)) : null,
    field("Message", h("textarea", { style: "min-height:170px" }, text)),
    h("div", { class: "row-btns", style: "justify-content:flex-start" }, btn("Copy message", () => copy(text, "Message copied.")), btn("Copy link", () => copy(link))),
  ], null);
}

function connectionDialog(c, after) {
  dialog(c.name, [
    h("p", { class: "soft small", style: "margin:0" }, c.what),
    h("p", { class: "soft small", style: "margin:0" }, c.where),
    ...c.fields.map((f) => field(f.label, input(f.name, f.value || "", {
      type: f.secret ? "password" : "text", autocomplete: "off", required: f.needed && !f.set,
      placeholder: f.secret && f.set ? "Saved. Leave empty to keep it." : "",
    }))),
    h("p", { class: "muted small", style: "margin:0" }, "Kept encrypted on the server. A saved key is never shown again."),
    c.typed_here ? h("a", { href: "#", class: "small", onclick: (e) => {
      e.preventDefault();
      if (!confirm(`Remove what was typed here for ${c.name}?`)) return;
      $("dialog").close();
      act(() => api(`/admin/connections/${c.key}`, "DELETE", {}), "Removed.");
    } }, "Remove what I typed here") : null,
  ], async (val) => {
    const out = await api(`/admin/connections/${c.key}`, "PUT", { values: val });
    flash(out.on ? `${c.name} is connected.` : "Saved. Some fields are still missing.");
    await (after ? after() : render());
  });
}

const setupVoice = () => act(async () => { const o = await api("/admin/voice/setup", "POST"); flash(o.done.join(", ")); });

PAGES.platform = async (v) => {
  const d = await api("/admin/platform");
  const on = d.connections.filter((c) => c.on).length;
  v.title = "Connections";
  v.sub = `${on} of ${d.connections.length} connected. Press Add, paste the key, save. Nothing to change on the server.`;
  v.actions = [btn("Set up voice agents", setupVoice, "primary")];
  v.body = [
    h("div", { class: "conns" }, ...d.connections.map((c) => h("div", { class: "card conn" },
      h("div", { class: "t" }, h("b", {}, c.name), pill(c.on ? "Connected" : "Not connected", c.on ? "ok" : "")),
      h("p", { class: "soft small" }, c.what),
      btn(c.on ? "Change" : "Add", () => connectionDialog(c), c.on ? "small" : "small primary")))),
    h("div", { class: "cols", style: "margin-top:16px" },
      panel("Voice agents (one per business type)", [
        h("div", { class: d.voice_auto.error ? "bad-text small" : "muted small" }, d.voice_auto.error ? `Automatic update failed: ${d.voice_auto.error}. Tried again every hour.`
          : d.voice_auto.at ? `Updated by itself ${ago(d.voice_auto.at)}. After each CRM update they get the new words and tools by themselves.` : "They update by themselves after each CRM update."),
        ...d.voice_agents.map((a) => h("div", { class: "item" }, pill(a.agent_id ? "Ready" : "Not set up", a.agent_id ? "ok" : ""),
        h("div", { class: "grow" }, h("div", { class: "t" }, a.niche), h("div", { class: "m" }, a.agent_id))))]),
      panel("Addresses to paste into Meta", [h("div", { class: "facts" },
        h("div", { class: "kv" }, h("span", {}, "Your address"), h("span", {}, d.public_base_url || "not set")),
        h("div", { class: "kv" }, h("span", {}, "WhatsApp webhook"), h("span", { class: "small" }, d.whatsapp_webhook)),
        h("div", { class: "kv" }, h("span", {}, "Meta webhook (lead ads, Messenger, Instagram)"), h("span", { class: "small" }, d.meta_webhook)),
        h("div", { class: "kv" }, h("span", {}, "Demo page for your ads"), h("a", { class: "small", href: d.demo_page, target: "_blank" }, d.demo_page)),
        h("div", { class: "kv" }, h("span", {}, "Chat model"), h("span", {}, d.chat_model)),
        h("div", { class: "kv" }, h("span", {}, "Voice languages"), h("span", {}, d.voice_languages.join(", "))))])),
  ];
};

// ---------------------------------------------------------------- start here

PAGES.start = async (v) => {
  const [st, d, co] = await Promise.all([api("/admin/start"), api("/admin/platform"), api("/admin/companies")]);
  const conn = (key) => d.connections.find((c) => c.key === key);
  const add = (key) => btn("Add the key", () => connectionDialog(conn(key)), "small primary");
  const go = (label, hash) => h("a", { class: "btn small primary", href: hash }, label);
  const text = {
    chat: ["Add the AI chat key", "So the AI can answer website chat and messages.", () => add("chat")],
    voice: ["Add the AI voice keys", "So the AI can answer and make phone calls.", () => add("voice")],
    agents: ["Create the voice agents", "One press. It makes an AI caller for each business type.", () => btn("Create them", setupVoice, "small primary")],
    demo: ["Make your first demo", "A ready dashboard with sample data and an AI agent, in a business's own name.", () => btn("Make a demo", () => companyDialog(co.niches, true, co.panels), "small primary")],
    talk: ["Talk to the AI agent", "In Companies press Open, then Try the AI agents. Speak or chat, then see it land in the dashboard.", () => go("Open Companies", "#admin")],
    email: ["Connect email sending", "Needed to send your pitch to the businesses you find.", () => btn("Connect", () => connectionDialog(conn("email")), "small primary")],
    find: ["Find businesses", "Pick a business type and a place. You get a list with phone, website and what they are missing.", () => go("Find businesses", "#find")],
    pitch: ["Send your first pitch", "In Find businesses press Make demo on a business, then Email. One email each.", () => go("Open the list", "#find")],
  };
  const steps = st.steps.filter((s) => text[s.key]);
  const next = steps.find((s) => !s.done);
  v.title = "Start here";
  v.sub = next ? "Do the steps from top to bottom. Each one has one button." : "All steps are done. Use the menu on the left.";
  v.body = [h("section", { class: "panel" }, progress(steps),
    h("div", { class: "steps" }, ...steps.map((s, i) => stepRow(i + 1, s.done, s === next, text[s.key][0], text[s.key][1], s.done ? null : text[s.key][2]()))))];
};

// ---------------------------------------------------------------- results

const tile = (n, label) => h("div", { class: "stat" }, h("b", {}, n ?? 0), h("span", {}, label));
const daysTabs = (page, days) => h("div", { class: "tabs" }, ...[7, 30, 90].map((n) =>
  h("button", { class: days === n ? "on" : "", onclick: () => (location.hash = `#${page}/${n}`) }, `${n} days`)));

PAGES.results = async (v, days = "30") => {
  const r = await api(`/api/results?days=${Number(days) || 30}`);
  const w = W();
  v.title = "Results";
  v.sub = `What the AI agents did for ${S.me.company.name} in the last ${r.days} days.`;
  v.body = [daysTabs("results", r.days),
    h("div", { class: "stats" },
      tile(r.leads, `New ${w.contacts.toLowerCase()}`), tile(r.hot, "Hot leads"), tile(r.calls, "Calls answered by the AI"),
      tile(r.after_hours_calls, "Calls outside opening hours"), tile(r.chats, "Chats answered by the AI"),
      tile(r.bookings_by_ai, `${w.bookings} booked by the AI`), tile(money(r.ai_booking_value) || 0, "Worth of the AI's bookings"),
      tile(`${r.hours_saved} h`, "Staff hours saved"), tile(money(r.won_value) || 0, "Won in this time"),
      tile(r.confirmed, "Confirmed by a reply"), tile(r.no_shows, "No-shows"), tile(r.ratings ? `${r.rating} / 5` : "-", `Customer rating (${r.ratings})`)),
    panel("How to read this", h("div", { class: "soft small", style: "display:grid;gap:6px" },
      h("span", {}, "Calls outside opening hours are the ones that would have been missed without the AI agent."),
      h("span", {}, "Staff hours saved counts the minutes of calls plus about 6 minutes for each chat."),
      h("span", {}, "The same numbers are sent to the owners by email every Monday morning.")))];
};

// ---------------------------------------------------------------- ads and sources

PAGES.sources = async (v, days = "30") => {
  const d = await api(`/api/sources?days=${Number(days) || 30}`);
  v.title = "Ads and sources";
  v.sub = "Where leads come from, what they turn into, and what each one costs.";
  const cur = d.currency;
  const spend = (r) => dialog(`Spend on ${r.name}`, [
    field(`What you spent (${cur})`, input("spend", r.spend || "", { type: "number", min: 0, required: true }), "Copy it from Meta Ads Manager. It is used for the cost per lead and per booking."),
  ], async (val) => { await api("/api/sources/spend", "PUT", { key: r.key, spend: Number(val.spend || 0) }); flash("Saved."); await render(); });
  const table = (rows, first, blank) => h("div", { class: "card tablewrap" }, rows.length ? h("table", { class: "t" },
    h("thead", {}, h("tr", {}, ...[first, "Leads", "Hot", "Booked", "Won", "Spend", "Cost per lead", "Cost per booking"].map((x) => h("th", {}, x)))),
    h("tbody", {}, ...rows.map((r) => h("tr", {},
      h("td", {}, h("b", {}, r.name)), h("td", {}, r.leads), h("td", {}, r.hot), h("td", {}, r.booked),
      h("td", { class: "nowrap" }, r.won ? `${r.won}${r.value ? "  " + money(r.value) : ""}` : ""),
      h("td", { class: "nowrap" }, r.spend ? `${cur} ${r.spend.toLocaleString()} ` : "", btn(r.spend ? "Change" : "Add spend", () => spend(r), "small")),
      h("td", { class: "nowrap" }, r.cost_per_lead ? `${cur} ${r.cost_per_lead.toLocaleString()}` : ""),
      h("td", { class: "nowrap" }, r.cost_per_booking ? `${cur} ${r.cost_per_booking.toLocaleString()}` : ""))))) : h("div", { class: "blank" }, blank));
  v.body = [daysTabs("sources", d.days),
    h("h2", { class: "h" }, "By ad"), table(d.ads, "Campaign / ad", "No lead from an ad yet. Leads from Meta lead forms and click-to-WhatsApp ads show here with the ad's name."),
    h("h2", { class: "h" }, "By source"), table(d.sources, "Source", "No leads in this time.")];
};

// ---------------------------------------------------------------- campaigns

PAGES.campaigns = async (v) => {
  const d = await api("/api/campaigns");
  const owner = S.me.user.role !== "staff";
  v.title = "Campaigns";
  v.sub = "One WhatsApp message or one email to many people: an offer, a new listing, Ramadan hours, a win-back.";
  if (owner) v.actions = [btn("New email campaign", () => emailCampaignDialog(d.mail)), btn("New WhatsApp campaign", () => campaignDialog(d.whatsapp), "primary")];
  const st = { sending: ["Sending", "follow_up"], done: ["Sent", "ok"], stopped: ["Stopped", ""] };
  v.body = [
    d.whatsapp ? null : h("div", { class: "demo-band" }, "Connect WhatsApp in Settings to send WhatsApp campaigns. Email campaigns work without it."),
    h("div", { class: "card tablewrap" }, d.campaigns.length ? h("table", { class: "t" },
      h("thead", {}, h("tr", {}, ...["Campaign", "Message", "People", "Sent", "Opened", "Failed", "", ""].map((x) => h("th", {}, x)))),
      h("tbody", {}, ...d.campaigns.map((c) => h("tr", {},
        h("td", {}, h("b", {}, c.name), h("div", { class: "muted small" }, when(c.at))), h("td", { class: "small" }, pill(c.channel === "email" ? "Email" : "WhatsApp"), " ", c.channel === "email" ? c.subject : c.template,
          c.send_at && c.status === "sending" && !c.sent ? h("div", { class: "muted" }, `Goes ${when(c.send_at)}`) : null),
        h("td", {}, c.total), h("td", {}, c.sent), h("td", {}, c.channel === "email" ? `${c.opens}${c.sent ? ` (${Math.round((c.opens / c.sent) * 100)}%)` : ""}` : ""), h("td", {}, c.failed || ""), h("td", {}, pill(...(st[c.status] || [c.status, ""]))),
        h("td", {}, owner && c.status === "sending" ? btn("Stop", () => act(() => api(`/api/campaigns/${c.id}/stop`, "POST"), "Stopped."), "small danger") : null)))))
      : h("div", { class: "blank" }, "No campaign yet.")),
    panel("Good to know", h("div", { class: "soft small", style: "display:grid;gap:6px" },
      h("span", {}, "WhatsApp only allows an approved template for a message you start. Make it in Meta Business (WhatsApp Manager, Message templates) with two values: {{1}} the first name, {{2}} your business name."),
      h("span", {}, "Messages go out between 9 AM and 8 PM, a few at a time. People who wrote STOP never get one."),
      h("span", {}, "Every reply lands in the Inbox and the AI agent answers it."),
      h("span", {}, "Email: goes to people who have an email address. Opened is a hint, not proof: some mail apps hide it and some load it by themselves.")))];
};

function emailCampaignDialog(ready) {
  if (!ready) return flash("Email sending is not set up yet (Connections, Email).", true);
  const count = h("span", { class: "muted small" }, "");
  const seg = (f) => ({ channel: "email", stage: f.stage.value, lead_status: f.lead_status.value, source: f.source.value, quiet_days: Number(f.quiet_days.value || 0), visited: f.visited.checked });
  const form = dialog("New email campaign", [
    field("Name (only you see it)", input("name", "", { required: true, placeholder: "Eid offer" })),
    field("Subject", input("subject", "", { required: true, maxlength: 200, placeholder: "{name}, a small gift from {business}" })),
    field("Message", h("textarea", { name: "body", required: true, style: "min-height:160px", placeholder: "Hi {name},\n\n..." }), "Words filled in: {name} {business} {agent}. An empty line starts a new paragraph."),
    field("When", select("when", [["best", "At the best time (Tuesday to Thursday, 10 AM UAE)"], ["now", "Now"]], "best")),
    h("h3", { class: "h" }, "Who gets it"),
    h("div", { class: "grid3" }, field("Stage", select("stage", [["", "Any stage"], ...stages().map((s) => [s.key, s.label])], "")),
      field("Lead", select("lead_status", [["", "Any"], ["hot", "Hot"], ["follow_up", "Follow up"], ["cold", "Cold"]], "")),
      field("Came from", select("source", [["", "Anywhere"], ...Object.entries(SOURCE)], ""))),
    h("div", { class: "grid2" }, field("Quiet for at least (days)", input("quiet_days", "", { type: "number", min: 0 })),
      h("label", { class: "check" }, h("input", { type: "checkbox", name: "visited" }), "Only people who visited before")),
    h("div", { class: "row-btns", style: "justify-content:flex-start" }, btn("Count the people", async () => {
      try { const o = await api("/api/campaigns/count", "POST", seg(form)); count.textContent = `${o.people} ${tr("people will get it.")}`; } catch (e) { flash(e.message, true); }
    }, "small"), count),
  ], async (val, f) => {
    const out = await api("/api/campaigns", "POST", { channel: "email", name: val.name, subject: val.subject, body: val.body, when: val.when, segment: seg(f) });
    flash(out.send_at ? `${out.people} people. It goes by itself ${when(out.send_at)}.` : `Sending to ${out.people} people.`);
    await render();
  }, "Start");
}

function campaignDialog(connected) {
  if (!connected) return flash("Connect WhatsApp in Settings first.", true);
  const count = h("span", { class: "muted small" }, "");
  const seg = (f) => ({ stage: f.stage.value, lead_status: f.lead_status.value, source: f.source.value, quiet_days: Number(f.quiet_days.value || 0), visited: f.visited.checked });
  const form = dialog("New WhatsApp campaign", [
    field("Name (only you see it)", input("name", "", { required: true, placeholder: "Eid offer" })),
    h("div", { class: "grid2" }, field("Approved template name", input("template", "", { required: true, placeholder: "eid_offer" })), field("Template language", input("language", "en"))),
    h("h3", { class: "h" }, "Who gets it"),
    h("div", { class: "grid3" }, field("Stage", select("stage", [["", "Any stage"], ...stages().map((s) => [s.key, s.label])], "")),
      field("Lead", select("lead_status", [["", "Any"], ["hot", "Hot"], ["follow_up", "Follow up"], ["cold", "Cold"]], "")),
      field("Came from", select("source", [["", "Anywhere"], ...Object.entries(SOURCE)], ""))),
    h("div", { class: "grid2" }, field("Quiet for at least (days)", input("quiet_days", "", { type: "number", min: 0 }), "Example: 60 to win back people you have not heard from."),
      h("label", { class: "check" }, h("input", { type: "checkbox", name: "visited" }), "Only people who visited before")),
    h("div", { class: "row-btns", style: "justify-content:flex-start" }, btn("Count the people", async () => {
      try { const o = await api("/api/campaigns/count", "POST", seg(form)); count.textContent = `${o.people} ${tr("people will get it.")}`; } catch (e) { flash(e.message, true); }
    }, "small"), count),
  ], async (val, f) => {
    const out = await api("/api/campaigns", "POST", { name: val.name, template: val.template, language: val.language, segment: seg(f) });
    flash(`Sending to ${out.people} people.`);
    await render();
  }, "Start sending");
}

// ---------------------------------------------------------------- social media

const PLAT = { facebook: "Facebook", instagram: "Instagram", linkedin: "LinkedIn", x: "X", telegram: "Telegram" };
const POST_STATUS = { draft: ["Waiting for your OK", "follow_up"], scheduled: ["Coming up", "brand"], posted: ["Posted", "ok"], partly: ["Partly posted", "hot"], failed: ["Failed", "hot"] };

// "2026-12-28T10:00" in the business's own clock, for a time box
function localInput(iso) {
  const d = iso ? new Date(iso) : new Date(Date.now() + 3600e3);
  const tz = S.me.company?.timezone || undefined;
  const p = Object.fromEntries(new Intl.DateTimeFormat("en-GB", { timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" })
    .formatToParts(d).map((x) => [x.type, x.value]));
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`;
}
const xLength = (t) => t.replace(/https?:\/\/\S+/g, "x".repeat(23)).length;

function readPicture(file) {
  return new Promise((ok, bad) => {
    if (!file) return bad(new Error("Pick a picture."));
    if (file.size > 4 * 1024 * 1024) return bad(new Error("The picture is over 4 MB. Make it smaller and try again."));
    const r = new FileReader();
    r.onload = () => ok(r.result);
    r.onerror = () => bad(new Error("The picture could not be read."));
    r.readAsDataURL(file);
  });
}

async function uploadPicture(file) {
  const data = await readPicture(file);
  return (await api("/api/social/media", "POST", { data, name: file.name })).media;
}

function postDialog(d, p = null) {
  const ready = d.platforms.filter((x) => x.ready);
  if (!ready.length) return flash("Connect at least one platform first (Integrations).", true);
  const picked = new Set(p ? p.platforms : ready.map((x) => x.key));
  let media = p?.media || null;
  const count = h("small", { class: "muted" }, "");
  const text = h("textarea", { name: "text", style: "min-height:150px", maxlength: 5000, placeholder: "What do you want to tell your customers?" }, p?.text || "");
  const thumbs = h("div", { class: "pic-grid" });
  const drawThumbs = () => thumbs.replaceChildren(
    ...d.media.map((m) => h("button", { type: "button", class: `pic ${media?.id === m.id ? "on" : ""}`, title: m.name, onclick: () => { media = media?.id === m.id ? null : m; drawThumbs(); recount(); } },
      h("img", { src: m.url, alt: "", loading: "lazy" }))),
    h("label", { class: "pic add" }, "Add a picture", h("input", { type: "file", accept: "image/jpeg,image/png,image/webp", hidden: true, onchange: async (e) => {
      try { const m = await uploadPicture(e.target.files[0]); d.media.unshift(m); media = m; drawThumbs(); recount(); } catch (err) { flash(err.message, true); }
    } })));
  const recount = () => {
    const f = text.closest("form");
    const on = f ? [...f.querySelectorAll("input[data-plat]:checked")].map((i) => i.dataset.plat) : [...picked];
    const t = text.value + (f?.link.value && !text.value.includes(f.link.value) ? `\n\n${f.link.value}` : "");
    const notes = [`${text.value.length} letters`];
    if (on.includes("x")) notes.push(xLength(t) > 280 ? `too long for X (${xLength(t)} of 280)` : `X: ${xLength(t)} of 280`);
    if (on.includes("instagram") && !media) notes.push("Instagram needs a picture");
    if (on.includes("instagram") && media && media.mime !== "image/jpeg") notes.push("Instagram only takes JPG pictures");
    count.textContent = notes.join(" . ");
    count.classList.toggle("bad-text", notes.length > 1 && /too long|needs|only takes/.test(notes.join(" ")));
  };
  text.addEventListener("input", recount);
  const at = input("at", localInput(p?.post_at), { type: "datetime-local" });
  const whenSel = select("when", [["best", "At the next good time"], ["now", "Post now"], ["at", "At a time I pick"], ["draft", "Keep as a draft"]], p?.post_at ? "at" : "best");
  const atBox = field("Day and time (your business time)", at);
  const showAt = () => { atBox.hidden = whenSel.value !== "at"; };
  whenSel.addEventListener("change", showAt);
  const form = dialog(p ? "Change the post" : "New post", [
    field("Post", text, count),
    field("Link (optional)", input("link", p?.link || "", { placeholder: "https://yourwebsite.com/offer", maxlength: 400, oninput: recount })),
    h("div", { class: "f" }, "Picture (optional)", thumbs),
    h("div", { class: "f" }, "Post on", h("div", { class: "row-btns", style: "justify-content:flex-start;flex-wrap:wrap" },
      ...d.platforms.map((x) => h("label", { class: "check" }, h("input", { type: "checkbox", "data-plat": x.key, checked: picked.has(x.key) && x.ready, disabled: !x.ready, onchange: recount }),
        x.ready ? x.name : `${x.name} (not connected)`)))),
    h("div", { class: "grid2" }, field("When", whenSel), atBox),
  ], async (val, f) => {
    const platforms = [...f.querySelectorAll("input[data-plat]:checked")].map((i) => i.dataset.plat);
    const body = { text: val.text, link: val.link, platforms, media_id: media?.id || null, when: val.when, at: val.at };
    const out = await api(p ? `/api/social/posts/${p.id}` : "/api/social/posts", p ? "PUT" : "POST", body);
    const st = out.post.status;
    flash(st === "posted" ? "Posted." : st === "failed" || st === "partly" ? "Some did not go out. The reason is on the post." : st === "draft" ? "Saved as a draft." : `It goes ${when(out.post.post_at)}.`, st === "failed");
    await render();
  }, p ? "Save" : "Save post");
  drawThumbs();
  showAt();
  recount();
  return form;
}

function writeDialog(d) {
  const ready = d.platforms.filter((x) => x.ready);
  if (!ready.length) return flash("Connect at least one platform first (Integrations).", true);
  dialog("Write posts with AI", [
    h("p", { class: "soft small" }, "The AI writes from what you sell and what your business says on Settings. It never makes up prices or offers. Each post waits for your OK."),
    field("About what (optional)", h("textarea", { name: "topic", style: "min-height:70px", maxlength: 600, placeholder: "Our new weekend opening hours, a tip for winter, the offer on page X..." })),
    h("div", { class: "grid2" }, field("How many", select("count", [[1, "1"], [2, "2"], [3, "3"], [5, "5"], [7, "7"]], 3)),
      h("label", { class: "check", style: "align-self:end" }, h("input", { type: "checkbox", name: "emoji" }), "Use an emoji")),
    h("div", { class: "f" }, "For", h("div", { class: "row-btns", style: "justify-content:flex-start;flex-wrap:wrap" },
      ...ready.map((x) => h("label", { class: "check" }, h("input", { type: "checkbox", "data-plat": x.key, checked: true }), x.name)))),
  ], async (val, f) => {
    const platforms = [...f.querySelectorAll("input[data-plat]:checked")].map((i) => i.dataset.plat);
    const out = await api("/api/social/write", "POST", { topic: val.topic, count: Number(val.count), platforms, emoji: !!val.emoji });
    flash(`${out.posts.length} posts written. Read them and press OK on the ones you like.`);
    await render();
  }, "Write");
}

function postCard(d, p) {
  const res = p.results || {};
  const plats = p.platforms.map((k) => {
    const r = res[k];
    if (!r) return pill(PLAT[k] || k);
    if (r.ok) return r.url ? h("a", { class: "pill ok", href: r.url, target: "_blank", rel: "noopener" }, PLAT[k]) : pill(PLAT[k], "ok");
    return pill(`${PLAT[k]}: not posted`, "hot");
  });
  const why = p.platforms.map((k) => res[k] && !res[k].ok ? h("div", { class: "bad-text small" }, `${PLAT[k]}: ${res[k].why}`) : null);
  const demo = Object.values(res).some((r) => r.demo);
  const s = POST_STATUS[p.status] || [p.status, ""];
  const t = p.stats || {};
  const buttons = [];
  if (p.status === "draft") buttons.push(btn("OK, post it", () => act(() => api(`/api/social/posts/${p.id}/approve`, "POST", {}), p.post_at ? `It goes ${when(p.post_at)}.` : "Scheduled."), "small primary"));
  if (["draft", "scheduled", "failed", "partly"].includes(p.status)) {
    buttons.push(btn("Change", () => postDialog(d, p), "small"));
    buttons.push(btn(p.status === "failed" || p.status === "partly" ? "Try again now" : "Post now", () => act(async () => {
      const o = await api(`/api/social/posts/${p.id}/now`, "POST", {});
      if (o.status !== "posted") throw new Error("Some did not go out. The reason is on the post.");
    }, "Posted."), "small"));
  }
  buttons.push(btn("Copy", () => act(() => api(`/api/social/posts/${p.id}/copy`, "POST", {}), "A copy is in your drafts."), "small"));
  buttons.push(btn("Delete", () => confirm(p.status === "posted" ? "Remove it from this list? It stays on the platforms." : "Delete this post?") &&
    act(() => api(`/api/social/posts/${p.id}`, "DELETE", {}), "Deleted."), "small danger"));
  return h("div", { class: "social-post" },
    p.media ? h("img", { class: "social-pic", src: p.media.url, alt: "", loading: "lazy" }) : null,
    h("div", { class: "grow" },
      h("div", { class: "row-btns", style: "justify-content:space-between;flex-wrap:wrap" },
        h("span", {}, pill(s[0], s[1]), " ", p.made_by === "ai" ? pill("Written by AI", "brand") : null),
        h("span", { class: "muted small" }, p.status === "posted" || p.status === "partly" ? `Posted ${when(p.posted_at)}` : p.post_at ? `Goes ${when(p.post_at)}` : "No time yet")),
      h("div", { class: "social-text" }, p.text),
      p.link ? h("div", { class: "small" }, h("a", { href: p.link, target: "_blank", rel: "noopener" }, p.link)) : null,
      h("div", { class: "row-btns", style: "justify-content:flex-start;flex-wrap:wrap;margin-top:6px" }, ...plats,
        t.likes || t.comments ? h("span", { class: "muted small" }, `${t.likes} likes, ${t.comments} comments${t.shares ? `, ${t.shares} shares` : ""}`) : null),
      ...why,
      demo ? h("div", { class: "muted small" }, "Demo: shown as posted, nothing was really sent.") : null,
      h("div", { class: "row-btns", style: "justify-content:flex-start;flex-wrap:wrap;margin-top:8px" }, ...buttons)));
}

PAGES.social = async (v, arg) => {
  const d = await api("/api/social");
  const isOwner = S.me.user.role !== "staff";
  const tab = ["waiting", "coming", "posted", "failed", "pictures", "autopilot"].includes(arg) ? arg : (d.month.waiting ? "waiting" : "coming");
  v.title = "Social media";
  v.sub = "Write once and post on Facebook, Instagram, LinkedIn, X and Telegram. The AI can write next week for you.";
  v.actions = [btn("Write with AI", () => writeDialog(d)), btn("New post", () => postDialog(d), "primary")];
  const stat = (n, label, cls = "") => h("div", { class: `stat ${cls}` }, h("b", {}, String(n)), h("span", {}, label));
  const m = d.month;
  const accounts = h("div", { class: "row-btns", style: "justify-content:flex-start;flex-wrap:wrap" },
    ...d.platforms.map((x) => pill(x.on ? `${x.name}: connected` : `${x.name}: not connected`, x.on ? "ok" : "")),
    h("a", { class: "btn small", href: "#integrations" }, icon("plug"), "Connect accounts"));
  const tabs = h("div", { class: "tabs" }, ...[["waiting", `Waiting for your OK (${m.waiting})`], ["coming", `Coming up (${m.coming})`], ["posted", "Posted"],
    ["failed", `Not posted (${m.failed})`], ["pictures", `Pictures (${d.media.length})`], ["autopilot", d.auto.on ? "Autopilot: on" : "Autopilot: off"]]
    .map(([k, label]) => h("a", { href: `#social/${k}`, class: tab === k ? "on" : "" }, label)));
  const list = (rows, empty) => rows.length ? h("div", { class: "stack" }, ...rows.map((p) => postCard(d, p))) : h("div", { class: "blank" }, empty);
  const byTime = (a, b) => new Date(a.post_at || 0) - new Date(b.post_at || 0);
  let body;
  if (tab === "waiting") body = list(d.posts.filter((p) => p.status === "draft").sort(byTime), "Nothing waits for your OK. Press Write with AI to get posts for the coming days.");
  else if (tab === "coming") body = list(d.posts.filter((p) => p.status === "scheduled").sort(byTime), "Nothing is planned. Press New post, or turn on the autopilot.");
  else if (tab === "posted") body = list(d.posts.filter((p) => p.status === "posted"), "Nothing posted yet.");
  else if (tab === "failed") body = list(d.posts.filter((p) => p.status === "failed" || p.status === "partly"), "Everything went out.");
  else if (tab === "pictures") {
    body = h("div", { class: "stack" },
      h("p", { class: "soft small" }, "Pictures you add here can be used in any post. The autopilot uses them in turn. Instagram only takes JPG pictures."),
      h("div", { class: "pic-grid big" },
        h("label", { class: "pic add" }, "Add pictures", h("input", { type: "file", multiple: true, accept: "image/jpeg,image/png,image/webp", hidden: true, onchange: async (e) => {
          for (const f of e.target.files) { try { await uploadPicture(f); } catch (err) { flash(`${f.name}: ${err.message}`, true); } }
          await render();
        } })),
        ...d.media.map((pic) => h("div", { class: "pic" }, h("img", { src: pic.url, alt: "", loading: "lazy" }),
          h("button", { type: "button", class: "pic-del", title: "Delete", onclick: () => confirm("Delete this picture?") && act(() => api(`/api/social/media/${pic.id}`, "DELETE", {}), "Deleted.") }, "x"),
          h("small", {}, pic.used ? `used ${pic.used}x` : "not used yet")))));
  } else {
    const a = d.auto;
    const form = h("form", { class: "stack" },
      h("label", { class: "check" }, h("input", { type: "checkbox", name: "on", checked: a.on }), "Turn on: the AI writes posts for the coming days by itself"),
      h("div", { class: "grid3" },
        field("Posts a week", select("per_week", [1, 2, 3, 4, 5, 7, 10, 14].map((n) => [n, String(n)]), a.per_week)),
        field("At (your business time)", input("time", a.time, { type: "time" })),
        field("Before it goes out", select("approve", [["1", "Wait for my OK"], ["0", "Post by itself"]], a.approve ? "1" : "0"))),
      h("div", { class: "f" }, "On these days", h("div", { class: "row-btns", style: "justify-content:flex-start;flex-wrap:wrap" },
        ...DAYS.map((day, i) => h("label", { class: "check" }, h("input", { type: "checkbox", "data-day": i, checked: a.days.includes(i) }), day.slice(0, 3))))),
      h("div", { class: "f" }, "Post on", h("div", { class: "row-btns", style: "justify-content:flex-start;flex-wrap:wrap" },
        ...d.platforms.map((x) => h("label", { class: "check" }, h("input", { type: "checkbox", "data-plat": x.key, checked: a.platforms.includes(x.key) && x.ready, disabled: !x.ready }),
          x.ready ? x.name : `${x.name} (not connected)`)))),
      field("What to post about (optional)", h("textarea", { name: "topics", style: "min-height:80px", maxlength: 1500, placeholder: "Our services, tips for customers, the weekend offer, new arrivals..." }, a.topics),
        "Empty: the AI takes turns with what you sell and useful tips. It never makes up prices or offers."),
      h("div", { class: "grid2" },
        h("label", { class: "check" }, h("input", { type: "checkbox", name: "images", checked: a.images }), "Use my pictures in turn"),
        h("label", { class: "check" }, h("input", { type: "checkbox", name: "emoji", checked: a.emoji }), "Use an emoji")),
      d.demo ? h("div", { class: "demo-band" }, "In a demo the autopilot is shown, but it does not write or post. It starts once the plan is live.") : null,
      isOwner ? h("div", { class: "row-btns" }, h("button", { type: "submit", class: "btn primary" }, "Save autopilot")) : h("p", { class: "muted small" }, "Only the owner can change the autopilot."));
    form.onsubmit = async (e) => {
      e.preventDefault();
      const val = Object.fromEntries(new FormData(form).entries());
      await act(() => api("/api/social/auto", "PUT", {
        on: !!val.on, per_week: Number(val.per_week), time: val.time, approve: val.approve === "1", topics: val.topics || "", images: !!val.images, emoji: !!val.emoji,
        days: [...form.querySelectorAll("input[data-day]:checked")].map((i) => Number(i.dataset.day)),
        platforms: [...form.querySelectorAll("input[data-plat]:checked")].map((i) => i.dataset.plat),
      }), "Saved.");
    };
    body = h("div", { class: "stack" }, panel("Autopilot", [form]),
      d.next_best.length ? h("p", { class: "muted small" }, `Next good times: ${d.next_best.map((x) => when(x)).join(", ")}`) : null);
  }
  const anyReady = d.platforms.some((x) => x.ready);
  const start = !anyReady
    ? h("div", { class: "demo-band" }, "Step 1: connect your Facebook page (or LinkedIn, X, Telegram). Then the AI can write and post for you.",
      h("a", { class: "btn small primary", href: "#integrations" }, icon("plug"), "Connect"))
    : !d.auto.on && isOwner
      ? h("div", { class: "demo-band" }, "Easiest start: the AI writes 3 posts a week from your services, and each one waits for your OK.",
        btn("Turn on in one click", () => act(async () => {
          const o = await api("/api/social/quick", "POST", {});
          flash(o.made ? `${o.made} posts written for the coming days. Read them and press OK.` : (o.why || "Autopilot is on."));
          location.hash = o.made ? "#social/waiting" : "#social/autopilot";
        }), "small primary"))
      : null;
  v.body = [
    start,
    h("div", { class: "stats" }, stat(m.posted, "posted in 30 days"), stat(m.likes, "likes"), stat(m.comments, "comments"),
      stat(m.waiting, "wait for your OK", m.waiting ? "warn" : ""), stat(m.coming, "coming up"), stat(m.failed, "not posted", m.failed ? "warn" : "")),
    panel("Your accounts", [accounts]),
    tabs,
    h("div", { class: "panel" }, body),
    h("p", { class: "muted small" }, "Likes and comments are read from Facebook and Instagram every few hours. Messages people send you on Messenger and Instagram land in the Inbox."),
  ];
};

// ---------------------------------------------------------------- automations

PAGES.automation = async (v) => {
  const d = await api("/api/automation");
  const a = d.automation, owner = S.me.user.role !== "staff", w = W();
  v.title = "Automations";
  v.sub = "What runs by itself, day and night. Words in {curly brackets} fill themselves: {name}, {business}, {agent}, {what}.";
  const on = (name, label, checked) => h("label", { class: "check" }, h("input", { type: "checkbox", name, checked }), label);
  const text = (name, value) => h("textarea", { name, style: "min-height:64px" }, value);
  const tpl = (name, value) => field("Template after 24 hours", input(name, value, { placeholder: "approved template name" }), "Used when their last message is older than 24 hours. Values: {{1}} first name, {{2}} business name.");
  const steps = [...a.followups, { hours: "", text: "", template: "" }].slice(0, 6);
  const form = h("form", { class: "stack" },
    d.whatsapp ? null : h("div", { class: "demo-band" }, "WhatsApp is not connected yet, so these messages cannot go out. Until then each one becomes a follow-up for the team instead. Connect it in Settings."),
    panel("1. Answer every new lead within a minute", [
      on("lead_reply_on", "Send a WhatsApp message at once to every new lead (ad forms, portals, your website form)", a.lead_reply_on),
      field("Message", text("lead_text", a.lead_text)), tpl("lead_template", a.lead_template),
      on("lead_call", `Also let ${S.me.company.agent_name} call them at once (9 AM to 6 PM)`, a.lead_call),
      d.can_call ? null : h("small", { class: "muted" }, "Needs a phone number for AI calls (Settings).")]),
    panel("2. Rescue missed calls", [
      on("missed_on", "When a caller hangs up early or does not answer our call, write to them on WhatsApp", a.missed_on),
      field("Message", text("missed_text", a.missed_text)), tpl("missed_template", a.missed_template)]),
    panel("3. Follow up until they answer", [
      on("followups_on", "Write again to leads who went quiet. It stops the moment they reply, book or write STOP.", a.followups_on),
      ...steps.map((s, i) => h("div", { class: "grid3 step" },
        field(i ? "Then after (hours)" : "After (hours)", input(`s_hours_${i}`, s.hours, { type: "number", min: 1, max: 1440, placeholder: "24" })),
        field("Message", h("textarea", { name: `s_text_${i}`, style: "min-height:64px", placeholder: "Leave empty to remove this step" }, s.text)),
        field("Template", input(`s_template_${i}`, s.template))))]),
    panel("4. Ask for a review after every visit", [
      on("review_on", `Two hours after a ${w.booking.toLowerCase()} is marked done, ask how it went (1 to 5)`, a.review_on),
      field("Message", text("review_text", a.review_text)), tpl("review_template", a.review_template),
      field("Your Google review link", input("review_url", a.review_url, { placeholder: "https://g.page/r/.../review" }),
        "Happy people (4 or 5) get this link. Unhappy people (1 to 3) get an apology and the team gets a follow-up, so it stays private.")]),
    panel("5. Bring people back", [
      on("recall_on", `Invite people back when their next visit is due (set the days on each ${w.item.toLowerCase()})`, a.recall_on),
      field("Message", text("recall_text", a.recall_text)),
      field("Template after 24 hours", input("recall_template", a.recall_template, { placeholder: "approved template name" }),
        "Values: {{1}} first name, {{2}} what they came for, {{3}} business name.")]),
    panel("6. Deposits and payments", [
      field("Your payment link", input("payment_link", a.payment_link, { placeholder: "https://..." }),
        "A link from your payment provider. The AI agents send it when a customer asks to pay or a deposit is needed. Mark a deposit paid on the booking."),
      field("Deposit (% of the price)", input("deposit_percent", a.deposit_percent || 0, { type: "number", min: 0, max: 100 }),
        "0 = no deposit. The system works out every total and deposit from your prices; the AI never does the sum itself.")]),
    panel("Confirm before it is booked", [
      on("confirm_first", `Every ${w.booking.toLowerCase()} the AI takes is only a request. It waits on the Home page for your Confirmed or Not available, and the AI never promises a date.`, a.confirm_first),
      field("Message when you press Confirmed", text("confirm_text", a.confirm_text), "Words filled in: {name} {what} {day} {time}. Your payment link is added when one is set."),
      field("Message when you press Not available", text("decline_text", a.decline_text))]),
    panel("7. Weekly report and alerts", [on("report_on", "Email the owners the results every Monday morning", a.report_on),
      on("alert_on", "Email the owners at once when a request waits for an OK or a customer wants a call back", a.alert_on !== false),
      d.mail ? null : h("small", { class: "muted" }, "Email sending is not set up on the server yet.")]),
    owner ? h("div", { class: "row-btns" }, h("button", { type: "submit", class: "btn primary" }, "Save automations")) : null);
  form.onsubmit = async (e) => {
    e.preventDefault();
    const val = Object.fromEntries(new FormData(form).entries());
    const followups = steps.map((_, i) => ({ hours: Number(val[`s_hours_${i}`] || 0), text: (val[`s_text_${i}`] || "").trim(), template: (val[`s_template_${i}`] || "").trim() }))
      .filter((s) => s.hours >= 1 && s.text.length > 1);
    const body = { followups };
    for (const k of ["lead_reply_on", "lead_call", "missed_on", "followups_on", "review_on", "recall_on", "report_on", "confirm_first", "alert_on"]) body[k] = !!val[k];
    body.deposit_percent = Math.max(0, Math.min(100, Number(val.deposit_percent || 0)));
    for (const k of ["lead_text", "lead_template", "missed_text", "missed_template", "review_text", "review_template", "review_url", "recall_text", "recall_template", "payment_link", "confirm_text", "decline_text"]) body[k] = (val[k] || "").trim();
    await act(() => api("/api/automation", "PUT", body), "Saved.");
  };
  v.body = [form];
};

// ---------------------------------------------------------------- plan

function payDialog(x, pay) {
  const due = pay.dues[x.key];
  const m = pay.methods;
  const ref = (method) => input("reference", "", { placeholder: method === "bank" ? "Transfer number or reference" : "Payoneer payment ID or reference", maxlength: 120 });
  const manual = (method, title, details) => {
    const box = ref(method);
    return h("div", { class: "pay-way" }, h("b", {}, title), h("div", { class: "pay-details" }, details),
      h("div", { class: "muted small" }, `Send $${due.amount}, then type the reference and press the button. Your plan starts at once; we confirm the payment within a day.`),
      box, btn(`I paid by ${title}`, () => act(async () => {
        const o = await api("/api/pay/manual", "POST", { plan: x.key, method, reference: box.value });
        flash(`Thank you. Your plan is on until ${o.until} while we confirm the payment.`);
        document.querySelector("dialog")?.close();
        await render();
      })));
  };
  dialog(`${x.label} plan: $${due.amount}`, [
    h("p", { class: "soft small", style: "margin:0" }, `${due.words}. Paid for 30 days; we remind you before the next month.`),
    pay.pending ? h("div", { class: "demo-band" }, `Your payment by ${pay.pending.method} (reference ${pay.pending.reference}) is being checked.`) : null,
    m.paypal ? h("div", { class: "pay-way" }, h("b", {}, "PayPal or card"), h("div", { class: "muted small" }, "Your plan starts the moment the payment goes through."),
      btn("Pay with PayPal or card", () => act(async () => { const o = await api("/api/pay/paypal", "POST", { plan: x.key }); location.href = o.url; }), "primary")) : null,
    m.payoneer && !pay.pending ? manual("payoneer", "Payoneer", m.payoneer) : null,
    m.bank && !pay.pending ? manual("bank", "Bank transfer", m.bank) : null,
  ], null);
}

PAGES.plan = async (v, arg) => {
  const [d, pay] = await Promise.all([api("/api/plan"), api("/api/pay").catch(() => null)]);
  const canPay = pay && (pay.methods.paypal || pay.methods.payoneer || pay.methods.bank) && S.me.user.role !== "staff";
  if (arg === "paid") flash("Payment received. Thank you: your plan is on.");
  if (arg === "check") flash("We are checking your payment with PayPal. Your plan switches on within a few minutes.");
  if (arg) history.replaceState(null, "", "#plan");
  const p = d.plan;
  const demo = p.key === "demo";
  const name = S.me.company.name;
  v.title = "Plan";
  v.sub = p.key === "trial" ? `Free trial: ${p.trial_days_left} days left.` : p.key === "ended" ? "The plan has ended. The AI agents are paused until it is renewed."
    : demo ? "This is a demo. Ask for a plan to make it your real workspace." : `${p.label}${p.paid_until ? ", paid until " + p.paid_until : ""}.`;
  const bar = (label, used, limit) => h("div", { class: "st" }, h("span", {}, label),
    h("div", { class: "track" }, h("div", { class: `fill ${used >= limit ? "full" : ""}`, style: `width:${Math.min(100, limit ? (used / limit) * 100 : 100)}%` })),
    h("span", { class: "n" }, `${used} / ${limit}`));
  // the message that reaches us: who they are, the plan, and the things they ticked
  const words = (x, wanted) => x
    ? `Hello, this is ${name}. I tried the demo and I want the ${x.label} plan.\n\nWhat I want:\n${wanted.map((w) => "- " + w).join("\n")}\n\nPlease contact me with the price.`
    : `Hello, this is ${name}. I tried the demo and I have a question about the plans.`;
  const ask = (x, card) => {
    const wanted = () => (card?.querySelector("input") ? [...card.querySelectorAll("input:checked")].map((i) => i.value) : (x?.features || []));
    const go = (by, link) => (e) => { e.currentTarget.href = link(); api("/api/seen", "POST", { plan: x ? x.key : "quick", by }).catch(() => {}); };
    const subject = x ? `${x.label} plan for ${name}` : `A question about the plans, ${name}`;
    return h("div", { class: "ask" },
      d.whatsapp ? h("a", { class: "btn wa", href: "#", target: "_blank", rel: "noopener", onclick: go("whatsapp", () => waLink(d.whatsapp, words(x, wanted()))) }, icon("chat"), x ? "Ask on WhatsApp" : "Quick contact on WhatsApp") : null,
      d.contact_email ? h("a", { class: "btn", href: "#", onclick: go("email", () => `mailto:${d.contact_email}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(words(x, wanted()))}`) }, icon("send"), x ? "Ask by email" : "Email us") : null);
  };
  const card = (x) => {
    const priced = x.price != null;
    const list = h("div", { class: "wants" }, ...(x.features || []).map((f) => priced ? h("span", { class: "want" }, icon("check"), h("span", {}, f))
      : h("label", { class: "want" }, h("input", { type: "checkbox", value: f, checked: true }), h("span", {}, f))));
    const el = h("div", { class: `panel plan ${x.key === p.key ? "on" : ""}` },
      h("h2", {}, x.label, x.key === p.key ? pill("Your plan", "ok") : d.chosen === x.key ? pill("You chose this", "follow_up") : null),
      priced ? h("div", { class: "price" }, h("b", {}, `$${x.price}`), h("span", { class: "muted" }, " a month"),
        x.setup ? h("div", { class: "muted small" }, `+ $${x.setup} once to set up`) : null) : null,
      h("div", { class: "soft small", style: "margin:8px 0" }, `${x.call_minutes} AI call minutes, ${x.ai_replies.toLocaleString()} AI chat replies, ${x.users} people, every month`),
      priced ? null : h("div", { class: "muted small" }, "Untick what you do not need. Your message tells us what you want."), list);
    if (d.is_demo && S.me.user.role !== "staff") {
      el.append(btn(d.chosen === x.key ? "Chosen: we will contact you" : "Choose this plan", () => act(async () => {
        const o = await api("/api/plan/choose", "POST", { plan: x.key });
        dialog(`Thank you: ${x.label} plan`, [
          h("p", {}, "Our team is told and contacts you shortly. When the plan starts, this demo becomes your own workspace: the sample data goes and everything you set up stays."),
          h("p", { class: "soft small" }, "Then you connect your website, WhatsApp or Facebook in two minutes on the Connect page, and your leads come in by themselves."),
          canPay ? btn("Pay now and start today", () => payDialog(x, pay), "primary") : o.pay_link ? h("a", { class: "btn primary", href: o.pay_link, target: "_blank", rel: "noopener" }, "Pay now and start today") : null,
          o.whatsapp ? h("a", { class: "btn", href: waLink(o.whatsapp, `Hello, this is ${name}. I chose the ${x.label} plan.`), target: "_blank", rel: "noopener" }, icon("chat"), "Message us on WhatsApp") : null,
        ], null);
      }), d.chosen === x.key ? "" : "primary"), canPay ? btn("Pay and start now", () => payDialog(x, pay), d.chosen === x.key ? "primary" : "") : null, ask(x, el));
    } else if (canPay) {
      el.append(btn(x.key === p.key ? "Pay for next month" : `Switch to ${x.label}`, () => payDialog(x, pay), x.key === p.key ? "primary" : ""));
    } else {
      el.append(x.pay_link ? h("a", { class: "btn primary", href: x.pay_link, target: "_blank", rel: "noopener" }, "Pay for this plan") : ask(x, el));
    }
    return el;
  };
  v.body = [
    demo ? h("div", { class: "panel quick" }, h("div", {}, h("b", {}, "Want this for your business?"),
      h("div", { class: "muted small" }, "Message us and we answer fast with the price for your business.")), ask(null, null)) : null,
    panel("This month", h("div", { class: "funnel" }, bar("AI call minutes", p.used.call_minutes, p.limits.call_minutes),
      bar("AI chat replies", p.used.ai_replies, p.limits.ai_replies), bar("People", p.used.users, p.limits.users))),
    p.calls_ok && p.chats_ok ? null : h("div", { class: "demo-band" }, "A limit is reached. The AI agents pause for the part that is used up; your team can still answer by hand. Upgrade to continue."),
    h("div", { class: "plans" }, ...d.plans.map(card)),
    pay?.pending ? h("div", { class: "demo-band" }, `Your payment by ${pay.pending.method} (reference ${pay.pending.reference}) is being checked. Your plan is on meanwhile.`) : null,
    pay?.refused ? h("div", { class: "demo-band" }, "We could not find your last payment. Please pay again, or reply to our email with the receipt.") : null,
    h("p", { class: "muted small" }, canPay ? "Pay on this page: the plan starts or renews by itself. We remind you by email before each new month."
      : demo ? "Press Choose this plan, or ask on WhatsApp or by email. Our team contacts you back and starts it." : "After you pay, the plan is switched on by our team, usually the same day.")].filter(Boolean);
};

// ---------------------------------------------------------------- find businesses (platform admin)

const FIND = { source: "all", niche: "", place: "Dubai Marina", radius: 10, status: "", said: null };
const SOURCE_BUTTONS = [["all", "All sources (best)"], ["osm", "OpenStreetMap (free)"], ["tomtom", "TomTom (free key)"], ["geoapify", "Geoapify (free key)"], ["google", "Google Maps"]];
const STEP = { new: ["New", ""], demo: ["Demo made", "brand"], pitched: ["Pitched", "follow_up"], replied: ["Replied", "hot"], won: ["Won", "ok"], skipped: ["Skipped", ""] };

PAGES.find = async (v) => {
  const d = await api(`/admin/prospects?${new URLSearchParams({ status: FIND.status })}`);
  FIND.niche = FIND.niche || d.niches[0].key;
  v.title = "Find businesses";
  v.sub = "Find businesses around a town, make each one a demo of its own, and send the pitch.";
  v.actions = [btn("Map keys", () => keysDialog(d.sources)), btn("Read websites", () => act(async () => {
    const o = await api("/admin/prospects/scan", "POST", { limit: 15 });
    flash(o.read ? `${o.read} websites read${o.left ? `, ${o.left} left: press again` : ""}.` : "Every website is read.");
  }))];
  const pills = h("div", { class: "tabs" }, ...SOURCE_BUTTONS.map(([k, label]) => h("button", { class: FIND.source === k ? "on" : "",
    title: k !== "all" && !d.sources[k] ? "Add its key first (Map keys)" : "",
    onclick: () => { if (k !== "all" && !d.sources[k]) return keysDialog(d.sources, k); FIND.source = k; render(); } },
  label, k !== "all" && k !== "osm" && !d.sources[k] ? " +" : "")));
  const kind = select("niche", d.niches.map((n) => [n.key, n.label]), FIND.niche);
  const place = input("place", FIND.place, { placeholder: "Dubai Marina, Abu Dhabi, Sharjah...", required: true });
  const radius = select("radius", [[3, "3 km"], [5, "5 km"], [10, "10 km"], [20, "20 km"], [40, "40 km"]], FIND.radius);
  const go = h("button", { type: "submit", class: "btn primary" }, "Find");
  const form = h("form", { class: "filters" }, kind, place, radius, go);
  form.onsubmit = async (e) => {
    e.preventDefault();
    Object.assign(FIND, { niche: kind.value, place: place.value, radius: Number(radius.value) });
    go.disabled = true;
    go.textContent = tr("Searching... up to a minute");
    try {
      FIND.said = await api("/admin/prospects/search", "POST", { niche: FIND.niche, place: FIND.place, radius_km: FIND.radius, source: FIND.source });
      FIND.status = "";
    } catch (err) { FIND.said = null; flash(err.message, true); }
    await render();
  };
  const said = FIND.said ? h("div", { class: "demo-band" }, h("span", {}, `${FIND.said.added} new, ${FIND.said.known} already known. `,
    Object.entries(FIND.said.sources).map(([k, t]) => `${k}: ${t}`).join("  |  "))) : null;
  const tab = (k, label) => h("button", { class: FIND.status === k ? "on" : "", onclick: () => { FIND.status = k; render(); } }, `${label} ${k ? d.counts[k] : Object.values(d.counts).reduce((a, b) => a + b, 0)}`);
  const site = (p) => !p.website ? pill("No website", "hot") : !p.scanned ? pill("Not read yet")
    : p.site_note ? pill(p.site_note) : [p.has_chat ? pill("Has chat", "ok") : pill("No chat", "hot"), p.has_booking ? pill("Has booking", "ok") : pill("No booking", "hot")];
  const rows = d.prospects.map((p) => h("tr", {},
    h("td", {}, h("b", {}, p.name), " ", pill(...STEP[p.status]), h("div", { class: "muted small" }, [p.niche, p.city, p.source.join(" + ")].filter(Boolean).join("  ")),
      p.website ? h("a", { class: "small", href: p.website, target: "_blank", rel: "noopener" }, p.website.replace("https://", "")) : null),
    h("td", { class: "small" }, p.phone || "", p.email ? h("div", {}, p.email) : null,
      p.emailed_at ? h("div", {}, p.opens ? pill(`Email opened ${p.opens}x`, "ok") : pill("Email not opened yet")) : p.send_at ? h("div", {}, pill(`Email goes ${when(p.send_at)}`, "follow_up")) : null, p.reviews ? h("div", { class: "muted" }, `${p.rating} / 5, ${p.reviews} reviews`) : null),
    h("td", {}, h("div", { class: "row-btns", style: "justify-content:flex-start" }, site(p))),
    h("td", { class: "small soft" }, p.company_id ? `Opened ${p.opened ?? 0}x, ${p.calls ?? 0} calls, ${p.chats ?? 0} chats` : ""),
    h("td", {}, h("div", { class: "row-btns" },
      btn(p.company_id ? "Pitch" : "Make demo", () => pitchDialog(p), p.company_id ? "small" : "small primary"),
      p.status === "pitched" ? btn("Replied", () => act(() => api(`/admin/prospects/${p.id}/status`, "POST", { status: "replied" }), "Marked."), "small") : null,
      p.status === "replied" ? btn("Won", () => act(() => api(`/admin/prospects/${p.id}/status`, "POST", { status: "won" }), "Well done."), "small") : null,
      p.status !== "skipped" ? btn("Skip", () => act(() => api(`/admin/prospects/${p.id}`, "DELETE"), "Skipped. It will not come back."), "small") : null))));
  v.body = [pills, form, said,
    h("div", { class: "tabs" }, tab("", "All"), ...Object.entries(STEP).map(([k, [label]]) => tab(k, label))),
    h("div", { class: "card tablewrap" }, rows.length ? h("table", { class: "t" },
      h("thead", {}, h("tr", {}, ...["Business", "Contact", "Their website", "Their demo", ""].map((x) => h("th", {}, x)))), h("tbody", {}, ...rows))
      : h("div", { class: "blank" }, "No business here yet. Pick a kind, type an area and press Find."))];
};

function keysDialog(sources, focus = "") {
  const row = (k, label, where) => field(`${label}${sources[k] ? " (saved)" : ""}`,
    input(k, "", { type: "password", autocomplete: "off", placeholder: sources[k] ? "Saved. Leave empty to keep it." : "Paste the key" }), where);
  const f = dialog("Map keys", [
    h("p", { class: "soft small", style: "margin:0" }, "OpenStreetMap needs no key. The others find more businesses, with phone numbers. Keys are kept encrypted and never shown again."),
    row("tomtom", "TomTom", "Free: developer.tomtom.com, make an account, copy the key. 2,500 searches a day."),
    row("geoapify", "Geoapify", "Free: geoapify.com, make a project, copy the API key. 3,000 searches a day."),
    row("google", "Google Maps", "console.cloud.google.com: turn on Places API (New) and make an API key. Needs a card on the Google account; it has the most businesses, with ratings and reviews."),
  ], async (val) => { await api("/admin/prospects/keys", "PUT", val); flash("Keys saved."); await render(); });
  if (focus) f.querySelector(`[name="${focus}"]`)?.focus();
}

async function pitchDialog(p) {
  let d;
  try {
    flash(p.company_id ? "Loading..." : "Making the demo... up to a minute");
    d = p.company_id ? await api(`/admin/prospects/${p.id}/pitch`) : await api(`/admin/prospects/${p.id}/demo`, "POST");
  } catch (e) { return flash(e.message, true); }
  if (d.site?.error) flash(`Their website could not be read (${d.site.error}). The demo has sample data.`, true);
  const text = h("textarea", { name: "text", style: "min-height:230px" }, d.text);
  const sent = d.prospect.emailed_at;
  dialog(`Pitch for ${p.name}`, [
    h("p", { class: "soft small", style: "margin:0" }, h("b", {}, "Why they should care: "), d.angle),
    d.page ? field("Their AI agent page", h("div", { class: "code" }, d.page)) : null,
    field("Message", text),
    h("div", { class: "row-btns", style: "justify-content:flex-start" },
      d.whatsapp ? h("a", { class: "btn primary", target: "_blank", rel: "noopener", href: d.whatsapp,
        onclick: () => api(`/admin/prospects/${p.id}/status`, "POST", { status: "pitched" }).then(render) }, "Send on WhatsApp") : null,
      d.prospect.email && !sent ? btn("Send by email", () => act(async () => {
        await api(`/admin/prospects/${p.id}/email`, "POST", { text: text.value }); $("dialog").close();
      }, `Emailed ${d.prospect.email}.`)) : null,
      d.prospect.email && !sent && !d.prospect.send_at ? btn("Send at the best time", () => act(async () => {
        const r = await api(`/admin/prospects/${p.id}/email`, "POST", { text: text.value, when: "best" }); $("dialog").close();
        flash(`It goes by itself ${when(r.send_at)}.`);
      })) : null,
      d.prospect.send_at && !sent ? btn("Do not send it", () => act(async () => {
        await api(`/admin/prospects/${p.id}/email`, "POST", { when: "cancel" }); $("dialog").close();
      }, "Taken out of the line.")) : null,
      btn("Copy message", () => copy(text.value, "Message copied.")),
      btn("Mark pitched", () => act(async () => { await api(`/admin/prospects/${p.id}/status`, "POST", { status: "pitched" }); $("dialog").close(); }, "Marked."))),
    h("small", { class: "muted" }, sent ? `Emailed ${when(sent)}. ${d.prospect.opens ? `Opened ${d.prospect.opens}x, last ${when(d.prospect.opened_at)}.` : "Not opened yet."} One email each.`
      : d.prospect.send_at ? `Waiting to go ${when(d.prospect.send_at)} (best time: Tuesday to Thursday, 10 AM UAE).` : !d.prospect.email ? "No email found for them. WhatsApp or the phone." : d.mail === false ? "Email sending is not set up on the server." : ""),
  ], null);
  render();
}

// ---------------------------------------------------------------- the bell

const BELL = { heard: null, items: [], ctx: null };
const bellKey = () => `bell:${S.me.company.id}`;
function ring() {
  $("bell").classList.remove("ringing"); void $("bell").offsetWidth; $("bell").classList.add("ringing");
  try {
    const ctx = BELL.ctx || (BELL.ctx = new (window.AudioContext || window.webkitAudioContext)());
    ctx.resume();
    [880, 1175].forEach((f, i) => {
      const o = ctx.createOscillator(), g = ctx.createGain(), t = ctx.currentTime + i * 0.18;
      o.type = "sine"; o.frequency.value = f;
      g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.25, t + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.5);
      o.connect(g).connect(ctx.destination); o.start(t); o.stop(t + 0.55);
    });
  } catch { /* no sound before the first click on the page: the red number still shows */ }
}
function drawBell() {
  const seen = Number(localStorage.getItem(bellKey()) || 0);
  const n = BELL.items.filter((x) => x.id > seen).length;
  $("bell-n").textContent = n > 9 ? "9+" : n; $("bell-n").hidden = !n;
  $("notices").replaceChildren(h("h3", {}, "New from your AI agents and customers"),
    ...(BELL.items.length ? BELL.items.map((a) => h("div", { class: `item ${a.contact_id ? "link" : ""} ${a.id > seen ? "fresh" : ""}`,
      onclick: () => { $("notices").hidden = true; if (a.contact_id) location.hash = `#contact/${a.contact_id}`; } },
    h("span", { class: "dot" }, icon(KIND_ICON[a.kind] || "note")),
    h("div", { class: "grow" }, h("div", { class: "t" }, a.contact || "Someone"), h("div", { class: "s" }, a.text)),
    h("span", { class: "m nowrap" }, ago(a.at)))) : [h("div", { class: "blank" }, "Nothing new yet.")]));
}
async function checkBell() {
  $("bellbox").hidden = !S.me?.company;
  if (!S.me?.company) { BELL.heard = null; return; }
  try {
    const d = await api("/api/notices");
    BELL.items = d.items;
    if (localStorage.getItem(bellKey()) === null) localStorage.setItem(bellKey(), d.last);   // the first visit: old news does not ring
    if (BELL.heard !== null && d.last > BELL.heard) {
      ring();
      try {
        if (window.Notification && Notification.permission === "granted" && document.hidden && d.items[0]) {
          new Notification(`${d.items[0].contact || "New"} - ${S.me.company.name}`, { body: d.items[0].text, tag: "crm-bell" });
        }
      } catch { /* phones without page notifications: the bell and the email alert still work */ }
      if (["", "#overview"].includes(location.hash) && !$("dialog").open) render();
    }
    BELL.heard = d.last;
    if ($("notices").hidden) drawBell();
  } catch { /* the bell can wait */ }
}
$("bell-icon").replaceChildren(icon("bell"));
$("bell").addEventListener("click", (e) => {
  e.stopPropagation();
  const box = $("notices");
  try { if (window.Notification && Notification.permission === "default") Notification.requestPermission(); } catch { /* not supported */ }
  drawBell();
  box.hidden = !box.hidden;
  $("bell").setAttribute("aria-expanded", String(!box.hidden));
  if (!box.hidden && BELL.items.length) { localStorage.setItem(bellKey(), BELL.items[0].id); $("bell-n").hidden = true; }
});
document.addEventListener("click", (e) => { if (!e.target.closest("#bellbox")) $("notices").hidden = true; });
setInterval(checkBell, 15000);

// ---------------------------------------------------------------- connect: where the leads come from

const SOURCE_ICON = { website: "home", whatsapp: "chat", facebook: "people", calls: "phone", email: "send", other: "plug" };

PAGES.connect = async (v, tab = "") => {
  const d = await api("/api/connect");
  const owner = S.me.user.role !== "staff";
  const on = d.sources.filter((s) => s.connected).length;
  v.title = "Connect";
  v.sub = on ? `${on} of ${d.sources.length} connected. Every lead from these lands in your CRM and is answered at once.`
    : "Connect where your leads come from. One code for your website, two fields for WhatsApp. No technical skills needed.";
  const status = (s) => s.last_lead ? pill(`Last lead ${ago(s.last_lead)}`, "ok") : s.connected ? pill("Connected", "ok") : pill("Not connected");
  const cards = h("div", { class: "connect-grid" }, ...d.sources.map((s) => h("a", { class: `panel conn ${s.connected ? "on" : ""}`, href: `#connect/${s.key}` },
    h("div", { class: "conn-top" }, h("span", { class: "conn-ic" }, icon(SOURCE_ICON[s.key] || "plug")), status(s)),
    h("b", {}, s.name), h("div", { class: "muted small" }, s.what),
    s.leads_30d ? h("div", { class: "small soft" }, `${s.leads_30d} leads in 30 days`) : null)));
  const code = (text) => h("div", {}, h("div", { class: "code" }, text), h("div", { class: "row-btns", style: "margin-top:8px" }, btn("Copy code", () => copy(text, "Code copied."), "small")));
  const pick = tab || "website";
  const body = { website: () => {
    const plat = h("div", { class: "stack" });
    const show = (p) => {
      plat.replaceChildren(h("h3", {}, p.name), h("ol", { class: "steps" }, ...p.steps.map((s) => h("li", {}, s))),
        p.key === "wordpress" ? h("a", { class: "btn primary", href: "/api/connect/wordpress.zip" }, icon("plug"), "Download the WordPress plugin") : code(d.snippet));
    };
    const tabs = h("div", { class: "tabs" }, ...d.platforms.map((p, i) => h("button", { type: "button", class: i === 0 ? "on" : "", onclick: (e) => {
      tabs.querySelectorAll("button").forEach((b) => b.classList.remove("on")); e.currentTarget.classList.add("on"); show(p);
    } }, p.name)));
    show(d.platforms[0]);
    return panel("Your website: chat and every contact form", [
      h("p", { class: "soft small", style: "margin:0 0 10px" }, "One line of code. It adds the AI chat, and every contact form on your website (WordPress, Shopify, Wix, any builder) sends its leads here by itself. Pick your website:"),
      tabs, plat,
      h("div", { class: "row-btns", style: "margin-top:14px" },
        owner ? btn("Check my website", (e) => act(async () => { e.target.disabled = true; const o = await api("/api/connect/check", "POST"); flash(o.why, !o.found); }), "primary") : null,
        btn("Send the steps to my web developer", () => copy(d.developer_note, "Message copied. Paste it to your developer.")),
        d.site_seen_at ? pill(`Seen on your website ${ago(d.site_seen_at)}`, "ok") : null),
    ]);
  }, whatsapp: () => {
    const f = h("form", { class: "stack" },
      h("ol", { class: "steps" }, h("li", {}, "Open business.facebook.com, WhatsApp Manager, API setup."), h("li", {}, "Copy the Phone number ID and make a permanent access token."),
        h("li", {}, "Paste both here and press Connect. We test them first; messages to your number are answered by the AI from then on.")),
      h("div", { class: "grid2" }, field("Phone number ID", input("phone_number_id", "")), field("Access token", input("token", "", { type: "password" }))),
      owner ? h("div", { class: "row-btns" }, h("button", { type: "submit", class: "btn primary" }, "Connect WhatsApp")) : null);
    f.onsubmit = async (e) => { e.preventDefault(); await act(async () => flash((await api("/api/integrations/whatsapp", "PUT", Object.fromEntries(new FormData(f).entries()))).why)); };
    return panel("WhatsApp Business", [f, h("p", { class: "muted small" }, "Stuck? Our team can do it with you on a short call.")]);
  }, facebook: () => {
    const f = h("form", { class: "stack" },
      h("ol", { class: "steps" }, h("li", {}, "In Meta Business Suite open Settings, Business assets, and copy your Facebook page ID (and Instagram account ID)."),
        h("li", {}, "Make a page access token (Meta for Developers, Graph API Explorer) with leads, messages and posting permissions."), h("li", {}, "Paste them here and press Connect. We test them first.")),
      h("div", { class: "grid2" }, field("Facebook page ID", input("page_id", "")), field("Instagram account ID", input("ig_id", ""))),
      field("Page access token", input("token", "", { type: "password" })),
      owner ? h("div", { class: "row-btns" }, h("button", { type: "submit", class: "btn primary" }, "Connect Facebook and Instagram")) : null);
    f.onsubmit = async (e) => { e.preventDefault(); await act(async () => flash((await api("/api/integrations/meta", "PUT", Object.fromEntries(new FormData(f).entries()))).why)); };
    return panel("Facebook and Instagram", [f]);
  }, calls: () => panel("Phone calls", [
    h("p", { class: "soft small" }, "Your AI agent can answer calls on a phone number and call new leads back. Our team connects the number for you: send us a message and it is done the same day."),
    h("a", { class: "btn primary", href: waLink(S.me.whatsapp || "", `Hello, please connect a phone number for ${S.me.company.name}.`), target: "_blank", rel: "noopener" }, icon("chat"), "Ask our team"),
  ]), email: () => panel("Lead emails", [
    h("p", { class: "soft small" }, "If portals or marketplaces send you leads by email, add that mailbox in Settings (Leads from portals by email). Each one becomes a lead and is answered at once."),
    h("a", { class: "btn", href: "#settings" }, "Open Settings"),
  ]), other: () => panel("Any other tool", [
    h("p", { class: "soft small", style: "margin:0 0 8px" }, "Zapier, Make, a booking system or your developer can send leads to this address. POST JSON with name, phone, email and message."),
    code(d.lead_address),
    h("p", { class: "muted small" }, "In Zapier: add the step Webhooks by Zapier, POST, paste this address, and map name, phone, email and message."),
  ]) }[pick] || (() => null);
  const more = h("div", { class: "demo-band" }, "More connections: your own email sending, payment link, LinkedIn, X and Telegram. Each one is tested before it is saved.",
    h("a", { class: "btn small", href: "#integrations" }, icon("gear"), "Open Integrations"));
  v.body = [cards, more, body()];
};

// ---------------------------------------------------------------- appearance: each business makes the dashboard its own

const SWATCHES = ["#0e6f63", "#1d4ed8", "#7c3aed", "#db2777", "#dc2626", "#ea580c", "#ca8a04", "#16a34a", "#0f172a", "#475569"];

PAGES.appearance = async (v) => {
  const d = await api("/api/appearance");
  const t = { ...(d.theme || {}) };
  t.menu = { ...(t.menu || {}) };
  v.title = "Appearance";
  v.sub = "Your colours, sidebar, icons and menu names. Changes show at once; press Save to keep them.";
  const preview = () => { S.me.theme = cleanCopy(t); drawShell(); };
  const cleanCopy = (x) => JSON.parse(JSON.stringify(x));
  const choice = (label, key, options) => field(label, h("div", { class: "seg" }, ...options.map(([val, text]) => h("button", { type: "button", class: (t[key] || options[0][0]) === val ? "on" : "", onclick: (e) => {
    t[key] = val; e.currentTarget.parentElement.querySelectorAll("button").forEach((b) => b.classList.remove("on")); e.currentTarget.classList.add("on"); preview();
  } }, text))));
  const colour = (label, key, fallback) => {
    const box = h("input", { type: "color", value: t[key] || fallback, oninput: (e) => { t[key] = e.target.value; preview(); } });
    return field(label, h("div", { class: "swatches" }, ...SWATCHES.map((c) => h("button", { type: "button", class: "sw", style: `background:${c}`, title: c, onclick: () => { t[key] = c; box.value = c; preview(); } })), box));
  };
  const items = navItems().filter(([k]) => k !== "group" && d.pages.includes(k));
  const menuRows = items.map(([key, label, ic]) => {
    const m = t.menu[key] || {};
    const set = (k, val) => { t.menu[key] = { ...(t.menu[key] || {}), [k]: val }; if (!val) delete t.menu[key][k]; preview(); };
    const iconPick = h("select", { onchange: (e) => set("icon", e.target.value) }, h("option", { value: "" }, "Default icon"), ...d.icons.map((n) => h("option", { value: n, selected: m.icon === n }, n)));
    return h("div", { class: "menu-row" }, icon(m.icon || ic),
      h("input", { value: m.label || "", placeholder: label, maxlength: 30, oninput: (e) => set("label", e.target.value.trim()) }), iconPick,
      ["settings", "appearance", "plan"].includes(key) ? h("span", { class: "muted small" }, "Always shown")
        : h("label", { class: "check" }, h("input", { type: "checkbox", checked: !m.hidden, onchange: (e) => set("hidden", !e.target.checked) }), "Show"));
  });
  v.actions = [btn("Back to default", () => { for (const k of Object.keys(t)) delete t[k]; t.menu = {}; preview(); render(); }),
    btn("Save", () => act(async () => { const o = await api("/api/appearance", "PUT", t); S.me.theme = o.theme; drawShell(); }, "Appearance saved."), "primary")];
  v.body = [h("div", { class: "cols" },
    h("div", { class: "stack" },
      panel("Colours", [colour("Main colour (buttons, links, chat bubble)", "brand", "#0e6f63"),
        choice("Sidebar", "sidebar", [["dark", "Dark"], ["light", "Light"], ["brand", "Main colour"]])]),
      panel("Style", [choice("Icons", "icons", [["line", "Thin"], ["bold", "Bold"], ["none", "No icons"]]),
        choice("Spacing", "density", [["comfortable", "Comfortable"], ["compact", "Compact"]]),
        choice("Corners", "corners", [["rounded", "Rounded"], ["square", "Square"]]),
        choice("Font", "font", [["Inter", "Modern"], ["System", "System"], ["Serif", "Classic"]])]),
      panel("Logo", [field("Logo address (https://...)", input("logo", t.logo || "", { placeholder: "https://yourbusiness.com/logo.png", oninput: (e) => { t.logo = e.target.value.trim(); preview(); } }),
        "A square picture looks best. Empty = the icon.")])),
    panel("Menu: names, icons, what shows", [h("div", { class: "menu-rows" }, ...menuRows)]))];
};

// colours, sidebar and icons from the business's own appearance
function applyTheme() {
  const t = S.me?.theme || {};
  const root = document.documentElement.style;
  const brand = /^#[0-9a-f]{6}$/i.test(t.brand || "") ? t.brand : "";
  const mix = (hex, to, k) => {
    const n = parseInt(hex.slice(1), 16), c = [n >> 16, (n >> 8) & 255, n & 255];
    return `rgb(${c.map((x) => Math.round(x + (to - x) * k)).join(",")})`;
  };
  if (brand) { root.setProperty("--brand", brand); root.setProperty("--brand-dark", mix(brand, 0, 0.25)); root.setProperty("--brand-tint", mix(brand, 255, 0.88)); }
  else ["--brand", "--brand-dark", "--brand-tint"].forEach((k) => root.removeProperty(k));
  const b = document.body.classList;
  for (const c of [...b]) if (c.startsWith("th-")) b.remove(c);
  b.add(`th-side-${t.sidebar || "dark"}`, `th-icons-${t.icons || "line"}`, `th-${t.density || "comfortable"}`, `th-${t.corners || "rounded"}`, `th-font-${(t.font || "Inter").toLowerCase()}`);
}

// ---------------------------------------------------------------- the parent panel: every client at a glance

const STATUS = { active: ["Active", "ok"], due_soon: ["Due soon", "follow_up"], overdue: ["Overdue", "hot"], ended: ["Ended", "hot"], trial: ["Trial", ""], demo: ["Demo", ""], off: ["Off", ""] };

PAGES.clients = async (v, show = "live") => {
  const d = await api("/admin/clients");
  const t = d.totals;
  v.title = "Clients";
  v.sub = "Every client's package, use and days left. Their customers and messages stay private.";
  v.actions = [btn("Send an update to clients", () => updateDialog(d.plans), "primary")];
  const list = d.clients.filter((c) => (show === "demos" ? c.is_demo : !c.is_demo));
  const stat = (n, label, cls = "") => h("div", { class: `stat ${cls}` }, h("b", {}, String(n)), h("span", {}, label));
  const meter = (used, limit, word) => h("div", { class: "meter" }, h("div", { class: "track" }, h("div", { class: `fill ${used >= limit ? "full" : ""}`, style: `width:${Math.min(100, limit ? (used / limit) * 100 : 0)}%` })),
    h("span", { class: "small soft" }, `${used.toLocaleString()} / ${limit.toLocaleString()} ${word}`));
  const startDlg = (c, renew = false) => dialog(renew ? `Renew ${c.name}` : `Start the plan for ${c.name}`, [
    h("p", { class: "soft small", style: "margin:0" }, renew ? "Adds the days to what is still paid, and emails the owner a thank-you."
      : "Do this after they paid. Their demo becomes their own workspace, the sample data goes, and the owner gets a welcome email with the Connect steps."),
    h("div", { class: "grid2" }, field("Plan", select("plan", d.plans.map((p) => [p.key, `${p.label}: $${p.setup} set-up, $${p.price} a month`]), c.chosen_plan || (c.plan in { starter: 1, growth: 1, pro: 1 } ? c.plan : "starter"))),
      field("Days", input("days", 30, { type: "number", min: 1, max: 400 }))),
  ], async (val) => {
    const o = await api(`/admin/clients/${c.id}/${renew ? "renew" : "start"}`, "POST", { plan: val.plan, days: Number(val.days) || 30 });
    flash(renew ? `Renewed until ${o.paid_until}.` : `Live until ${o.paid_until}. ${o.cleared} sample items removed.`);
    await render();
  }, renew ? "Renew" : "Start plan");
  v.body = [
    h("div", { class: "stats" }, stat(t.live, "live clients"), stat(`$${t.monthly.toLocaleString()}`, "a month"), stat(t.due_soon, "due in 7 days", t.due_soon ? "warn" : ""),
      stat(t.overdue, "overdue", t.overdue ? "bad" : ""), stat(t.chose, "demos that chose a plan", t.chose ? "warn" : ""), stat(t.to_check, "payments to check", t.to_check ? "warn" : "")),
    h("div", { class: "tabs" }, h("a", { class: show !== "demos" ? "on" : "", href: "#clients" }, `Clients (${d.clients.filter((c) => !c.is_demo).length})`),
      h("a", { class: show === "demos" ? "on" : "", href: "#clients/demos" }, `Demos (${t.demos})`)),
    h("div", { class: "card tablewrap" }, list.length ? h("table", { class: "t" },
      h("thead", {}, h("tr", {}, ...["Client", "Package", "Days left", "Call minutes", "AI replies", "Connected", ""].map((x) => h("th", {}, x)))),
      h("tbody", {}, ...list.map((c) => h("tr", {},
        h("td", {}, h("b", {}, c.name), " ", pill(...STATUS[c.status]), c.pending ? pill("Payment to check", "hot") : null,
          h("div", { class: "muted small" }, `${c.city}${c.last_active ? `, active ${ago(c.last_active)}` : ""}`),
          c.pending ? h("div", { class: "small" }, `$${c.pending.amount} by ${c.pending.method}, ref ${c.pending.reference}, ${ago(c.pending.at)}`)
            : c.last_paid ? h("div", { class: "muted small" }, `Last paid $${c.last_paid.amount} by ${c.last_paid.method}, ${ago(c.last_paid.at)}`) : null),
        h("td", {}, c.is_demo ? (c.chosen_plan ? pill(`Chose ${c.chosen_label}`, "follow_up") : h("span", { class: "muted small" }, "Not chosen yet")) : c.plan_label,
          c.monthly ? h("div", { class: "muted small" }, `$${c.monthly} a month`) : null),
        h("td", {}, c.days_left == null ? "" : c.days_left < 0 ? h("b", { class: "bad-text" }, `${-c.days_left} days late`) : `${c.days_left} days`,
          c.paid_until ? h("div", { class: "muted small" }, `until ${c.paid_until}`) : null),
        h("td", {}, meter(c.call_minutes, c.call_limit, "min")),
        h("td", {}, meter(c.ai_replies, c.reply_limit, "")),
        h("td", { class: "small" }, c.connected.length ? c.connected.join(", ") : h("span", { class: "muted" }, "Nothing yet"),
          c.own_ai ? h("div", { class: "muted" }, `Own AI key: ${c.own_ai}`) : null),
        h("td", {}, h("div", { class: "row-btns" },
          c.pending ? btn("Payment received", () => act(() => api(`/admin/clients/${c.id}/payment`, "POST", { received: true }), "Confirmed. The month is complete."), "small primary") : null,
          c.pending ? btn("Not received", () => { if (confirm(`Stop the plan for ${c.name}? They are emailed that the payment was not found.`)) act(() => api(`/admin/clients/${c.id}/payment`, "POST", { received: false }), "Stopped. They were emailed."); }, "small danger") : null,
          c.is_demo ? btn("Start plan", () => startDlg(c), c.chosen_plan ? "small primary" : "small") : btn("Renew", () => startDlg(c, true), "small"),
          c.owner_email ? h("a", { class: "btn small", href: `mailto:${c.owner_email}` }, "Email") : null)))))) : h("div", { class: "blank" }, show === "demos" ? "No demos." : "No clients yet. Start a plan from the Demos tab.")),
  ];
};

function updateDialog(plans) {
  dialog("Send an update to clients", [
    h("p", { class: "soft small", style: "margin:0" }, "A new feature or news. It shows in their dashboard; tick email to also send it to the owners. Pick plans to tell only the clients who do not have a feature yet."),
    field("Title", input("title", "", { required: true, maxlength: 160, placeholder: "New: the AI now calls your missed leads back" })),
    field("Message", h("textarea", { name: "body", required: true, maxlength: 3000, rows: 5 })),
    field("Link (optional)", input("link", "", { placeholder: "https://greatodeal.com/..." })),
    h("div", { class: "f" }, "Who gets it", h("div", { class: "checks" }, ...plans.map((p) => h("label", { class: "check" }, h("input", { type: "checkbox", name: "plan", value: p.key }), p.label)),
      h("label", { class: "check" }, h("input", { type: "checkbox", name: "to_demos" }), "Demos too")), h("small", {}, "Nothing ticked = every client.")),
    h("label", { class: "check" }, h("input", { type: "checkbox", name: "email" }), "Also email it to the owners"),
  ], async (val, form) => {
    const o = await api("/admin/updates", "POST", { title: val.title, body: val.body, link: val.link || "", to_demos: !!val.to_demos, email: !!val.email,
      plans: [...form.querySelectorAll('input[name="plan"]:checked')].map((x) => x.value) });
    flash(`Sent to ${o.companies} clients${o.emailed ? `, ${o.emailed} emailed` : ""}.`);
    await render();
  }, "Send");
}

PAGES.updates = async (v) => {
  const d = await api("/admin/updates");
  v.title = "Updates to clients";
  v.sub = "News and new features you sent. Clients see them in their dashboard.";
  v.actions = [btn("Send an update", () => updateDialog(d.plans), "primary")];
  v.body = [panel("Sent", d.updates.map((u) => h("div", { class: "item" }, h("div", { class: "grow" }, h("div", { class: "t" }, u.title), h("div", { class: "m" }, u.body),
    h("div", { class: "muted small" }, `${when(u.at)}  ${u.plans.length ? u.plans.join(", ") : "every client"}${u.to_demos ? " and demos" : ""}${u.emailed ? `, ${u.emailed} emailed` : ""}`)))))];
};

// ---------------------------------------------------------------- their own AI key: lowest cost or best quality

PAGES.ai = async (v) => {
  const d = await api("/api/ai");
  const owner = S.me.user.role !== "staff";
  v.title = "AI models";
  v.sub = d.on ? `Your own AI key answers your chats, WhatsApp and messages (${d.using}). No reply limit from your plan.`
    : "Included in your plan: our AI answers, within your plan's monthly replies. Or add your own key: your account pays the AI directly, and the reply limit goes away.";
  const st = { provider: d.provider || "openai", tier: d.tier || "cheap" };
  const prov = () => d.providers.find((p) => p.key === st.provider);
  const modelBox = input("model", d.model, { placeholder: "Model name, e.g. gpt-4.1-mini" });
  const keyBox = input("key", "", { type: "password", autocomplete: "off", placeholder: d.has_key && d.provider === st.provider ? "Saved. Leave empty to keep it." : "Paste your API key" });
  const where = h("small", {}, "");
  const tierBox = h("div", { class: "tier-cards" });
  const result = h("div", { class: "small" });
  const drawTiers = () => {
    const p = prov();
    where.textContent = `${tr("Get a key at")} ${p.where}.`;
    keyBox.placeholder = d.has_key && d.provider === st.provider ? tr("Saved. Leave empty to keep it.") : tr("Paste your API key");
    const card = (key, title, model, note) => h("button", { type: "button", class: `tier ${st.tier === key ? "on" : ""}`, onclick: () => { st.tier = key; drawTiers(); } },
      h("b", {}, title), h("span", { class: "muted small" }, model), h("span", { class: "small soft" }, note));
    tierBox.replaceChildren(card("cheap", "Lowest cost", p.cheap, "Fast and cheap. Right for most chats and bookings."),
      card("best", "Best quality", p.best, "The smartest answers, for hard questions. Costs more per reply."),
      card("custom", "Choose a model", "any model name", "Type the exact model name your provider gives."));
    modelBox.closest(".f").hidden = st.tier !== "custom";
  };
  const body = () => ({ provider: st.provider, tier: st.tier, model: modelBox.value.trim(), key: keyBox.value.trim() });
  const show = (o) => {
    result.replaceChildren(o.ok ? pill(`Works: answered in ${(o.ms / 1000).toFixed(1)} s with ${o.model}`, "ok") : h("span", { class: "bad-text" }, o.why || "It did not answer."));
  };
  const provSelect = select("provider", d.providers.map((p) => [p.key, p.name]), st.provider);
  provSelect.onchange = (e) => { st.provider = e.target.value; drawTiers(); };
  const form = h("div", { class: "stack" },
    field("AI provider", provSelect),
    h("div", { class: "f" }, "Model", tierBox),
    field("Model name", modelBox),
    field("API key", keyBox, where),
    owner ? h("div", { class: "row-btns" },
      btn("Test the key", async (e) => {
        e.target.disabled = true; result.replaceChildren(h("span", { class: "muted" }, "Testing..."));
        try { show(await api("/api/ai/test", "POST", body())); } catch (err) { show({ ok: false, why: err.message }); } finally { e.target.disabled = false; }
      }),
      btn("Test and use it", async (e) => {
        e.target.disabled = true;
        try { const o = await api("/api/ai", "PUT", body()); flash("Saved. Your own AI answers from the next message."); show({ ok: true, ms: o.last_test?.ms || 0, model: o.using }); await render(); }
        catch (err) { show({ ok: false, why: err.message }); } finally { e.target.disabled = false; }
      }, "primary"),
      d.has_key ? btn("Stop using my key", () => confirm(tr("Go back to the AI included in your plan?")) && act(() => api("/api/ai", "DELETE"), "Back to the included AI."), "danger") : null) : null,
    result);
  drawTiers();
  v.body = [h("div", { class: "cols" },
    panel(d.on ? "Your own AI key" : "Add your own AI key", form),
    h("div", { class: "stack" },
      panel("Now in use", [h("div", { class: "item" }, pill(d.on ? "Your key" : "Included", d.on ? "ok" : ""),
        h("div", { class: "grow" }, h("div", { class: "t" }, d.on ? `${d.providers.find((p) => p.key === d.provider)?.name}: ${d.using}` : "Our AI, inside your plan"),
          h("div", { class: "m" }, d.last_test?.at ? `Last tested ${ago(d.last_test.at)}` : "")))]),
      panel("Good to know", [h("ul", { class: "steps" },
        h("li", {}, "Lowest cost is right for most businesses: answers, bookings and follow-ups."),
        h("li", {}, "Best quality costs more per reply; use it if your customers ask long or hard questions."),
        h("li", {}, "The key is tested before it is used, kept encrypted, and never shown again."),
        h("li", {}, "If your key stops working (no credit), a person from your team is asked to answer the chat."),
        h("li", {}, "Phone calls keep using the voice included in your plan."))]))),
  ];
};

// ---------------------------------------------------------------- integrations: every connection, each with a Test button

const INTEG_FIELDS = {
  whatsapp: { steps: ["business.facebook.com, WhatsApp Manager, API setup.", "Copy the Phone number ID and make a permanent access token."],
    fields: [["phone_number_id", "Phone number ID"], ["token", "Access token", "secret", "has_token"]] },
  meta: { steps: ["Meta Business Suite, Settings: copy the page ID (and the Instagram account ID).", "Make a page access token with leads and messages permissions."],
    fields: [["page_id", "Facebook page ID"], ["ig_id", "Instagram account ID (optional)"], ["token", "Page access token", "secret", "has_token"]] },
  mailbox: { steps: ["The mailbox where portals send your lead emails.", "Use an app password (Gmail: Google account, Security, App passwords)."],
    fields: [["host", "Mail server", "", "", "imap.gmail.com"], ["user", "Email address"], ["password", "App password", "secret", "has_password"]] },
  email: { steps: ["Your own address for campaigns and receipts.", "Gmail: smtp.gmail.com, port 465, and an app password."],
    fields: [["host", "Mail server", "", "", "smtp.gmail.com"], ["port", "Port", "", "", "465"], ["user", "Login (email)"], ["password", "App password", "secret", "has_password"],
      ["from", "From address", "", "", "hello@yourbusiness.com"], ["name", "From name", "", "", "Your business"]] },
  payment: { steps: ["A payment link from Stripe, PayPal or your bank (any https link).", "The AI sends it when a booking needs a deposit."],
    fields: [["link", "Payment link", "", "", "https://buy.stripe.com/..."]] },
  x: { steps: ["developer.x.com: make a project and an app (the free plan can post).", "In the app's settings set User authentication to Read and Write.",
    "Keys and tokens: copy the API key and secret, then make the access token and secret (after Read and Write is set)."],
    fields: [["x_key", "API key", "secret", "has_x"], ["x_secret", "API key secret", "secret", "has_x"], ["x_token", "Access token", "secret", "has_x"], ["x_token_secret", "Access token secret", "secret", "has_x"]] },
  linkedin: { steps: ["linkedin.com/developers: make an app and add the products Sign In with LinkedIn and Share on LinkedIn.",
    "Make an access token with openid, profile and w_member_social (the token tool in the app). Tokens last 60 days.",
    "For a company page: type its number. That needs LinkedIn's page permission (Community Management) on your app."],
    fields: [["li_token", "Access token", "secret", "has_li"], ["org", "Company page number (optional)", "", "", "12345678"]] },
  telegram: { steps: ["In Telegram open @BotFather, send /newbot and copy the bot token.", "Add the bot to your channel as an admin that can post.", "Type the channel's @name (or its ID)."],
    fields: [["tg_token", "Bot token", "secret", "has_tg"], ["chat", "Channel", "", "", "@yourchannel"]] },
};

PAGES.integrations = async (v) => {
  const d = await api("/api/integrations");
  const owner = S.me.user.role !== "staff";
  const working = d.items.filter((i) => i.on && i.last_test?.ok !== false).length;
  v.title = "Integrations";
  v.sub = `${working} of ${d.items.length} working. Add your keys, press Test, and each one starts working once the test passes.`;
  const status = (i) => i.last_test && !i.last_test.ok ? pill("Test failed", "hot")
    : i.on ? pill(i.last_test?.at ? `Working, tested ${ago(i.last_test.at)}` : "Connected", "ok") : pill("Not connected");
  const card = (i) => {
    if (i.key === "ai") {
      return panel(i.name, [h("div", { class: "row-btns", style: "justify-content:space-between" }, h("span", { class: "soft small" }, i.what), status(i)),
        h("a", { class: "btn", href: "#ai" }, icon("bolt"), i.on ? "Change the AI model" : "Add your AI key")]);
    }
    const spec = INTEG_FIELDS[i.key];
    const result = h("div", { class: "small" }, i.last_test && !i.last_test.ok ? h("span", { class: "bad-text" }, i.last_test.why) : i.last_test?.ok ? h("span", { class: "soft" }, i.last_test.why) : null);
    const form = h("form", { class: "stack" },
      h("ol", { class: "steps" }, ...spec.steps.map((s) => h("li", {}, s))),
      h("div", { class: "grid2" }, ...spec.fields.map(([name, label, secret, has, ph]) => field(label, input(name, secret ? "" : (i.values[name] ?? ""),
        { type: secret ? "password" : "text", autocomplete: "off", placeholder: secret && i.values[has] ? "Saved. Leave empty to keep it." : ph || "" })))),
      i.key === "email" && d.email_to ? h("label", { class: "check" }, h("input", { type: "checkbox", name: "send_test" }), `Send a test email to ${d.email_to}`) : null,
      result);
    const vals = () => { const o = Object.fromEntries(new FormData(form).entries()); o.send_test = !!o.send_test; return o; };
    const show = (o) => result.replaceChildren(o.ok ? pill(o.why, "ok") : h("span", { class: "bad-text" }, o.why));
    if (owner) {
      form.append(h("div", { class: "row-btns" },
        btn("Test", async (e) => {
          e.target.disabled = true; result.replaceChildren(h("span", { class: "muted" }, "Testing..."));
          try { show(await api(`/api/integrations/${i.key}/test`, "POST", vals())); } catch (err) { show({ ok: false, why: err.message }); } finally { e.target.disabled = false; }
        }),
        btn(i.on ? "Test and save changes" : "Test and connect", async (e) => {
          e.target.disabled = true;
          try { const o = await api(`/api/integrations/${i.key}`, "PUT", vals()); flash(o.why); await render(); }
          catch (err) { show({ ok: false, why: err.message }); e.target.disabled = false; }
        }, "primary"),
        i.on ? btn("Remove", () => confirm(`Disconnect ${i.name}?`) && act(() => api(`/api/integrations/${i.key}`, "DELETE"), "Removed."), "danger") : null));
    }
    return panel(i.name, [h("div", { class: "row-btns", style: "justify-content:space-between" }, h("span", { class: "soft small" }, i.what), status(i)), form]);
  };
  v.body = [h("div", { class: "integ-grid" }, ...d.items.map(card)),
    h("p", { class: "muted small" }, "Keys are kept encrypted and never shown again. Your website code and lead address are on the Connect page. Phone calls use the voice included in your plan; our team connects your phone number.")];
};

// ---------------------------------------------------------------- help: "how do I...?" in short steps

async function helpDialog(first = "") {
  const box = h("div", { class: "help-answer" });
  const q = input("question", first, { placeholder: "How do I connect WhatsApp?", maxlength: 400, autocomplete: "off" });
  const team = S.me.whatsapp ? h("a", { class: "btn small", href: waLink(S.me.whatsapp, `Hello, I need help with ${S.me.company?.name || "my CRM"}.`), target: "_blank", rel: "noopener" }, icon("chat"), "Ask our team on WhatsApp") : null;
  const show = (a) => box.replaceChildren(
    h("h3", { class: "h" }, a.title),
    a.steps.length > 1 ? h("ol", { class: "steps" }, ...a.steps.map((x) => h("li", {}, x))) : h("p", { style: "white-space:pre-wrap" }, a.steps[0] || ""),
    h("div", { class: "row-btns", style: "justify-content:flex-start;flex-wrap:wrap" },
      a.link ? h("a", { class: "btn primary small", href: a.link, onclick: () => $("dialog").close() }, a.label || "Open the page") : null,
      a.from === "none" ? team : null),
    a.more?.length ? h("div", { class: "muted small", style: "margin-top:8px" }, "Also: ", ...a.more.map((t, i) => [i ? ", " : "", h("a", { href: "#", onclick: (e) => { e.preventDefault(); q.value = t; ask(); } }, t)])) : null);
  const ask = async () => {
    if (q.value.trim().length < 2) return;
    box.replaceChildren(h("span", { class: "muted" }, "Looking..."));
    try { show(await api("/api/help", "POST", { question: q.value.trim() })); } catch (e) { box.replaceChildren(h("span", { class: "bad-text" }, e.message)); }
  };
  q.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); ask(); } });
  let topics = [];
  try { topics = (await api("/api/help")).topics; } catch { /* the box still works */ }
  dialog("Help", [
    h("p", { class: "soft small", style: "margin:0" }, "Ask in your own words. You get short steps and a button to the right page."),
    h("div", { class: "row-btns", style: "justify-content:flex-start" }, q, btn("Ask", ask, "primary")),
    box,
    h("div", { class: "help-topics" }, ...topics.map((t) => h("a", { href: "#", class: "pill", onclick: (e) => { e.preventDefault(); q.value = t.title; ask(); } }, t.title))),
    team,
  ], null);
  q.focus();
  if (first) ask();
}

// ---------------------------------------------------------------- start

$("help").addEventListener("click", () => helpDialog());
$("logout").addEventListener("click", async () => { try { await api("/auth/logout", "POST"); } finally { location.href = "/login"; } });
$("password").addEventListener("click", () => dialog(S.me.user.has_password ? "Change password" : "Set a password", [
  S.me.user.has_password ? field("Current password", input("current", "", { type: "password", required: true })) : null,
  field("New password", input("new", "", { type: "password", required: true, minlength: 8 }), "At least 8 characters."),
], async (val) => { await api("/auth/password", "POST", val); flash("Password saved."); await load(); }));
$("language").addEventListener("click", async () => { setLang(lang() === "ar" ? "en" : "ar"); drawShell(); await render(); });
window.addEventListener("hashchange", render);
try {
  await load();
  await render();
  checkBell();
} catch (e) {
  $("page").replaceChildren(h("div", { class: "blank" }, e.message));
}
