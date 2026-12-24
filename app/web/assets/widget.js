// The chat bubble for a business's own website, and every contact form on it sent to the CRM as a lead:
//   <script src="https://crm.example.com/widget.js" data-key="CHAT_KEY" async></script>
// data-forms="off" keeps the forms out; data-chat="off" hides the bubble and only captures forms.
(() => {
  const me = document.currentScript || document.querySelector("script[data-key][src*='widget.js']");
  if (!me || window.__crmChat) return;
  window.__crmChat = true;
  const key = me.dataset.key;
  const base = new URL(me.src).origin;
  const color = me.dataset.color || "#0e6f63";
  const ar = (me.dataset.lang || document.documentElement.lang || "").toLowerCase().startsWith("ar");
  const rtl = ar || document.documentElement.dir === "rtl";
  const T = ar
    ? { chat: "محادثة", fast: "نرد عادةً فوراً", write: "اكتب رسالة", send: "إرسال", down: "المحادثة غير متاحة الآن.", typing: "يكتب...", open: "تحدث معنا" }
    : { chat: "Chat", fast: "Usually answers at once", write: "Write a message", send: "Send", down: "The chat is not available right now.", typing: "is writing...", open: "Chat with us" };
  // ---- every contact form on the site becomes a lead (WordPress, Shopify, Wix, any builder)
  if (me.dataset.forms !== "off") {
    const pick = (form, test) => {
      for (const el of form.querySelectorAll("input, textarea, select")) {
        const words = `${el.name} ${el.id} ${el.type} ${el.placeholder || ""} ${el.getAttribute("autocomplete") || ""} ${el.getAttribute("aria-label") || ""}`.toLowerCase();
        if (el.value && test(words, el)) return el.value.trim();
      }
      return "";
    };
    const secret = /pass|card|cvv|cvc|ccnum|cc-|iban|ssn|security/;
    let lastSent = "";
    document.addEventListener("submit", (e) => {
      const form = e.target;
      if (!(form instanceof HTMLFormElement) || form.closest("[data-crm-skip]")) return;
      if ([...form.elements].some((el) => el.type === "password" || secret.test(`${el.name} ${el.id} ${el.getAttribute("autocomplete") || ""}`.toLowerCase()))) return;
      const email = pick(form, (w, el) => el.type === "email" || /e-?mail/.test(w));
      const phone = pick(form, (w, el) => el.type === "tel" || /phone|mobile|tel|whatsapp|cell/.test(w));
      if (!email && !phone) return;          // a search box or a newsletter without contact: nothing to follow up
      const first = pick(form, (w) => /first.?name|fname|given/.test(w));
      const last = pick(form, (w) => /last.?name|lname|surname|family/.test(w));
      const name = pick(form, (w) => /(^|\W)(your-)?name(\W|$)|full.?name|contact.?name/.test(w)) || [first, last].filter(Boolean).join(" ");
      const message = pick(form, (w, el) => el.tagName === "TEXTAREA" || /message|comment|enquiry|inquiry|question|details|note/.test(w));
      const sig = `${email}|${phone}`;
      if (sig === lastSent) return;
      lastSent = sig;
      fetch(`${base}/leads/${key}`, {
        method: "POST", keepalive: true, headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: name.slice(0, 160), email: email.slice(0, 200), phone: phone.slice(0, 40), message: message.slice(0, 1000),
          source: "Website form", page: location.href.slice(0, 300) }),
      }).catch(() => {});
    }, true);
  }
  if (me.dataset.chat === "off") return;

  const store = `crm-chat-${key}`;
  let visitor = localStorage.getItem(store) || "", after = 0, started = false, agent = "Assistant";

  const host = document.createElement("div");
  host.style.cssText = `position:fixed;bottom:20px;${rtl ? "left" : "right"}:20px;z-index:2147483000;`;
  const root = host.attachShadow({ mode: "open" });
  root.innerHTML = `
  <style>
    * { box-sizing: border-box; font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
    .open { width: 58px; height: 58px; border-radius: 50%; border: 0; background: ${color}; color: #fff; cursor: pointer; box-shadow: 0 6px 20px rgba(0,0,0,.22); display: grid; place-items: center; }
    .open svg { width: 26px; height: 26px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
    .box { position: absolute; bottom: 72px; ${rtl ? "left" : "right"}: 0; width: min(370px, calc(100vw - 24px)); height: min(540px, calc(100vh - 110px)); background: #fff; border-radius: 16px; box-shadow: 0 16px 50px rgba(0,0,0,.25); display: none; flex-direction: column; overflow: hidden; }
    .box.on { display: flex; }
    .head { background: ${color}; color: #fff; padding: 14px 16px; display: flex; justify-content: space-between; align-items: center; }
    .head b { font-size: 15px; } .head small { display: block; opacity: .85; font-size: 12px; }
    .head button { background: none; border: 0; color: #fff; font-size: 22px; cursor: pointer; line-height: 1; }
    .msgs { flex: 1; overflow-y: auto; padding: 14px; display: flex; flex-direction: column; gap: 8px; background: #f6f8f9; }
    .m { max-width: 85%; padding: 8px 12px; border-radius: 12px; font-size: 14px; line-height: 1.45; white-space: pre-wrap; word-wrap: break-word; }
    .them { background: #fff; border: 1px solid #e3e8eb; align-self: flex-start; color: #12262b; }
    .me { background: ${color}; color: #fff; align-self: flex-end; }
    .note { align-self: center; font-size: 12px; color: #7d9096; }
    form { display: flex; gap: 8px; padding: 10px; border-top: 1px solid #e3e8eb; }
    input { flex: 1; border: 1px solid #dde4e8; border-radius: 10px; padding: 9px 11px; font-size: 14px; }
    form button { background: ${color}; color: #fff; border: 0; border-radius: 10px; padding: 0 14px; font-weight: 600; cursor: pointer; }
  </style>
  <div class="box" part="box" dir="${rtl ? "rtl" : "ltr"}"><div class="head"><div><b class="title">${T.chat}</b><small>${T.fast}</small></div><button class="x" aria-label="Close">&times;</button></div>
    <div class="msgs"></div><form><input maxlength="1000" placeholder="${T.write}" aria-label="${T.write}"><button>${T.send}</button></form></div>
  <button class="open" aria-label="${T.open}"><svg viewBox="0 0 24 24"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12Z"/></svg></button>`;
  document.body.appendChild(host);
  const box = root.querySelector(".box"), msgs = root.querySelector(".msgs"), form = root.querySelector("form"), text = root.querySelector("input");

  function add(cls, t) {
    const p = document.createElement("div");
    p.className = `m ${cls}`;
    p.textContent = t;
    msgs.appendChild(p);
    msgs.scrollTop = msgs.scrollHeight;
    return p;
  }
  function show(list) {
    for (const m of list || []) {
      if (m.id <= after) continue;
      add(m.from === "me" ? "me" : "them", m.text);
      after = m.id;
    }
  }
  async function post(path, body) {
    const r = await fetch(`${base}/chat/${key}/${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || "Not sent.");
    return d;
  }
  async function start() {
    if (started) return;
    started = true;
    try {
      const d = await post("start", { visitor, lang: ar ? "ar" : "" });
      visitor = d.visitor;
      agent = d.agent;
      localStorage.setItem(store, visitor);
      root.querySelector(".title").textContent = `${d.agent}, ${d.name}`;
      add("them", d.greeting);
      show(d.messages);
    } catch (e) {
      started = false;
      add("note", T.down);
    }
  }
  root.querySelector(".open").addEventListener("click", () => { box.classList.toggle("on"); if (box.classList.contains("on")) { start(); text.focus(); } });
  root.querySelector(".x").addEventListener("click", () => box.classList.remove("on"));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const t = text.value.trim();
    if (!t || !visitor) return;
    text.value = "";
    add("me", t);
    const wait = add("note", `${agent} ${T.typing}`);
    try {
      const d = await post("send", { visitor, text: t, after });
      wait.remove();
      after = Math.max(after, ...(d.messages || []).filter((m) => m.from === "me").map((m) => m.id));
      show(d.messages);
    } catch (err) {
      wait.remove();
      add("note", err.message);
    }
  });
  setInterval(async () => {
    if (!visitor || !box.classList.contains("on") || document.hidden) return;
    try {
      const d = await (await fetch(`${base}/chat/${key}/messages?visitor=${encodeURIComponent(visitor)}&after=${after}`)).json();
      show((d.messages || []).filter((m) => m.from !== "me"));
    } catch { /* next time */ }
  }, 8000);
})();
