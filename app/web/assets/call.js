// The demo page: one button that starts a voice call with the receptionist in the browser.
import { RetellClient } from "https://cdn.jsdelivr.net/npm/retell-client-js-sdk@3.0.4/+esm";

const $ = (id) => document.getElementById(id);
const button = $("call"), text = $("call-text"), state = $("state"), talk = $("talk"), phone = $("phone");
const TOOL_WORDS = {
  check_availability: "Checking the calendar",
  book_appointment: "Booking the visit",
  find_appointment: "Looking up the visit",
  cancel_appointment: "Cancelling the visit",
  reschedule_appointment: "Moving the visit",
};

let cfg = null;
let call = null;

function say(message, bad = false) {
  state.textContent = message;
  state.classList.toggle("bad", bad);
}

function setLive(live) {
  phone.classList.toggle("live", live);
  button.classList.toggle("end", live);
  text.textContent = live ? "End the call" : "Start the call";
}

function draw(items) {
  const lines = (items || [])
    .filter((i) => (i.role === "agent" || i.role === "user") ? i.content : i.role === "tool_call_invocation" && TOOL_WORDS[i.name])
    .sort((a, b) => (a.time_sec || 0) - (b.time_sec || 0));
  if (!lines.length) return;
  talk.replaceChildren(...lines.map((i) => {
    const p = document.createElement("p");
    p.className = "line " + (i.role === "tool_call_invocation" ? "tool" : i.role);
    p.textContent = i.role === "tool_call_invocation" ? TOOL_WORDS[i.name] : i.content;
    return p;
  }));
  talk.scrollTop = talk.scrollHeight;
}

function ended() {
  call = null;
  setLive(false);
  button.disabled = false;
  if (!state.classList.contains("bad")) say("Call ended. The summary is on the clinic dashboard in about a minute.");
}

function start() {
  say("Connecting… allow the microphone if your browser asks.");
  button.disabled = true;
  try {
    const client = new RetellClient({ key: cfg.public_key });
    call = client.createWebCall({
      agent_id: cfg.agent_id,
      transcript: true,
      hooks: {
        onStatus: (status) => {
          if (status === "live") {
            setLive(true);
            button.disabled = false;
            say("You are on the call. Just talk.");
          }
        },
        onTranscript: (items) => draw(items),
        onError: (error) => say(error?.message || "The call could not start. Check the microphone and try again.", true),
        onEnd: ended,
      },
    });
  } catch (error) {
    say(error?.message || "The call could not start.", true);
    ended();
  }
}

button.addEventListener("click", async () => {
  if (call) {
    button.disabled = true;
    try { await call.end(); } catch { ended(); }
  } else {
    start();
  }
});

try {
  cfg = await (await fetch("/api/config")).json();
  $("clinic").textContent = cfg.clinic;
  document.querySelectorAll("[data-agent]").forEach((el) => (el.textContent = cfg.agent));
  document.title = `${cfg.clinic}: AI receptionist demo`;
  if (cfg.ready) {
    button.disabled = false;
    say("Ready when you are.");
  } else {
    say("Not connected yet: the voice keys are not set on the server.", true);
  }
} catch {
  say("The server did not answer. Refresh the page.", true);
}
