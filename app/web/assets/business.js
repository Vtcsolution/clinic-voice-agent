// A business's AI page: a voice call in the browser, and a chat with the same agent.
import { RetellClient } from "https://cdn.jsdelivr.net/npm/retell-client-js-sdk@3.0.4/+esm";

const $ = (id) => document.getElementById(id);
const slug = location.pathname.split("/").filter(Boolean)[1] || "";
const TOOL_WORDS = {
  search_items: "Checking what we have", check_availability: "Checking the calendar", book: "Booking it",
  find_booking: "Looking it up", cancel_booking: "Cancelling it", reschedule_booking: "Moving it",
  save_lead: "Noting your details", request_callback: "Passing it to the team",
};
let cfg = null, call = null;

function line(where, cls, text) {
  const p = document.createElement("p");
  p.className = `line ${cls}`;
  p.textContent = text;
  where.append(p);
  where.scrollTop = where.scrollHeight;
}

// ---------------------------------------------------------------- the call
const button = $("call"), state = $("state"), lines = $("lines"), phone = $("phone");
function say(text, bad = false) { state.textContent = text; state.classList.toggle("bad", bad); }
function live(on) { phone.classList.toggle("live", on); button.textContent = on ? "End the call" : "Start the call"; button.classList.toggle("end", on); }
function draw(items) {
  const keep = (items || []).filter((i) => ((i.role === "agent" || i.role === "user") && i.content) || (i.role === "tool_call_invocation" && TOOL_WORDS[i.name]));
  if (!keep.length) return;
  lines.replaceChildren();
  for (const i of keep) line(lines, i.role === "tool_call_invocation" ? "tool" : i.role, i.role === "tool_call_invocation" ? TOOL_WORDS[i.name] : i.content);
}
function ended() {
  call = null;
  live(false);
  button.disabled = false;
  if (!state.classList.contains("bad")) say("Call ended. Thank you.");
}
function start() {
  say("Connecting... allow the microphone if your browser asks.");
  button.disabled = true;
  try {
    const client = new RetellClient({ key: cfg.voice.public_key });
    call = client.createWebCall({
      agent_id: cfg.voice.agent_id,
      retell_llm_dynamic_variables: cfg.voice.variables,
      metadata: cfg.voice.metadata,
      transcript: true,
      hooks: {
        onStatus: (s) => { if (s === "live") { live(true); button.disabled = false; say("You are on the call. Just talk."); } },
        onTranscript: draw,
        onError: (e) => say(e?.message || "The call could not start. Check the microphone and try again.", true),
        onEnd: ended,
      },
    });
  } catch (e) {
    say(e?.message || "The call could not start.", true);
    ended();
  }
}
button.addEventListener("click", async () => {
  if (call) { button.disabled = true; try { await call.end(); } catch { ended(); } } else start();
});

// ---------------------------------------------------------------- the chat
const msgs = $("msgs"), form = $("say"), text = $("text");
const store = `chat-visitor-${slug}`;
let visitor = localStorage.getItem(store) || "", after = 0;
function show(list) {
  for (const m of list) {
    if (m.id <= after) continue;
    line(msgs, m.from === "me" ? "user" : "agent", m.text);
    after = m.id;
  }
}
async function startChat() {
  const r = await fetch(`/chat/${cfg.chat_key}/start`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ visitor }) });
  const d = await r.json();
  visitor = d.visitor;
  localStorage.setItem(store, visitor);
  line(msgs, "agent", d.greeting);
  show(d.messages || []);
}
form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const t = text.value.trim();
  if (!t) return;
  text.value = "";
  line(msgs, "user", t);
  const typing = document.createElement("p");
  typing.className = "line tool";
  typing.textContent = `${cfg.agent} is writing...`;
  msgs.append(typing);
  msgs.scrollTop = msgs.scrollHeight;
  try {
    const r = await fetch(`/chat/${cfg.chat_key}/send`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ visitor, text: t, after }) });
    const d = await r.json();
    typing.remove();
    if (!r.ok) throw new Error(d.detail || "Not sent.");
    after = Math.max(after, ...(d.messages || []).filter((m) => m.from === "me").map((m) => m.id));
    show(d.messages || []);
  } catch (err) {
    typing.remove();
    line(msgs, "tool", err.message);
  }
});
setInterval(async () => {
  if (!visitor || document.hidden) return;
  try {
    const d = await (await fetch(`/chat/${cfg.chat_key}/messages?visitor=${encodeURIComponent(visitor)}&after=${after}`)).json();
    show((d.messages || []).filter((m) => m.from !== "me"));
  } catch { /* try again next time */ }
}, 8000);

// ---------------------------------------------------------------- start
try {
  const r = await fetch(`/api/public/business/${encodeURIComponent(slug)}`);
  if (!r.ok) throw new Error("This page does not exist.");
  cfg = await r.json();
  document.title = `${cfg.name}: talk to ${cfg.agent}`;
  $("name").textContent = cfg.name;
  $("tag").textContent = cfg.is_demo ? "Demo" : cfg.niche_label;
  document.querySelectorAll("[data-agent]").forEach((el) => (el.textContent = cfg.agent));
  $("hours").textContent = `Open: ${cfg.hours}`;
  $("foot").textContent = cfg.is_demo ? `A demo of AI agents by ${cfg.brand}. Sample business data. Please do not share private details.` : `AI agents by ${cfg.brand}.`;
  if (cfg.demo_lines?.length) {
    $("tries").hidden = false;
    $("lines-to-try").replaceChildren(...cfg.demo_lines.map((t) => Object.assign(document.createElement("li"), { textContent: `"${t}"` })));
  }
  if (cfg.voice.ready) { button.disabled = false; say("Ready when you are."); } else say("The phone agent is not switched on yet. The chat works.", true);
  await startChat();
} catch (e) {
  say(e.message, true);
}
