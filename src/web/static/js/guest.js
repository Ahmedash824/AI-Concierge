/* AI Concierge guest page: landing (catalog) + streaming chat. No build step, no dependencies. */
(() => {
  "use strict";
  const BOOT = window.__CONCIERGE__;
  const T = BOOT.tenant;
  const CATALOG = BOOT.catalog || { categories: {}, items: [] };
  const params = new URLSearchParams(location.search);
  const EMBED = params.get("embed") === "1";
  const DEBUG = BOOT.debug || false;
  const $ = (id) => document.getElementById(id);
  const store = {
    get: (k) => { try { return localStorage.getItem(k); } catch { return null; } },
    set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* private mode */ } },
  };

  const UI = {
    en: {
      eyebrow: "Digital concierge", cta: "Chat with your concierge", ask: "Ask", request: "Request",
      from: "from", online: "Online · replies instantly", placeholder: "Type your message…",
      disclaimer: "AI assistant · prices and availability are confirmed by our team",
      contact: "Contact us", call: "Call", email: "Email", talk: "Talk to our team", reference: "Reference",
      tellMe: (t) => `Tell me about ${t}`, wantRequest: (t) => `I'd like to request: ${t}`,
      errBusy: "You're sending messages a little fast — please wait a moment.",
      errNet: "Connection problem. Please try again.", sources: "Sources", powered: "AI Concierge",
      langLabel: "العربية", close: "Close", send: "Send",
    },
    ar: {
      eyebrow: "الكونسيرج الرقمي", cta: "تحدث مع الكونسيرج", ask: "اسأل", request: "اطلب",
      from: "يبدأ من", online: "متصل · يرد فوراً", placeholder: "اكتب رسالتك…",
      disclaimer: "مساعد ذكي · يؤكد فريقنا الأسعار والتوفر",
      contact: "تواصل معنا", call: "اتصال", email: "البريد", talk: "التحدث مع الفريق", reference: "الرقم المرجعي",
      tellMe: (t) => `أخبرني عن ${t}`, wantRequest: (t) => `أرغب في طلب: ${t}`,
      errBusy: "أنت ترسل الرسائل بسرعة، من فضلك انتظر لحظة.",
      errNet: "مشكلة في الاتصال، حاول مرة أخرى.", sources: "المصادر", powered: "AI Concierge",
      langLabel: "English", close: "إغلاق", send: "إرسال",
    },
  };

  // ---------- state ----------
  const langs = T.languages.filter((l) => UI[l]);
  const pickLang = () => {
    const wanted = params.get("lang") || store.get(`concierge:${T.id}:lang`);
    if (wanted && langs.includes(wanted)) return wanted;
    const nav = (navigator.language || "").slice(0, 2);
    return langs.includes(nav) ? nav : T.default_language;
  };
  let lang = pickLang();
  const sidKey = `concierge:${T.id}:sid`;
  let sessionId = store.get(sidKey);
  if (!sessionId) {
    sessionId = (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random()).replace(/[^a-zA-Z0-9]/g, "").slice(0, 32);
    store.set(sidKey, sessionId);
  }
  let busy = false;
  let greeted = false;
  const tr = (obj) => (obj ? obj[lang] || obj.en || obj.ar || "" : "");
  const s = () => UI[lang];
  const itemsById = Object.fromEntries(CATALOG.items.map((i) => [i.id, i]));

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const fmtPrice = (item) => {
    if (item.price_from == null) return null;
    const num = new Intl.NumberFormat(lang === "ar" ? "ar-EG" : "en-US").format(item.price_from);
    return { main: `${s().from} ${num} ${item.currency || ""}`.trim(), unit: tr(item.price_unit) };
  };

  // ---------- theme ----------
  const root = document.documentElement.style;
  const b = T.branding;
  root.setProperty("--primary", b.primary_color);
  root.setProperty("--accent", b.accent_color);
  root.setProperty("--bg", b.background_color);
  if (b.hero_image) $("heroBg").style.backgroundImage = `url("${b.hero_image}")`;

  // ---------- landing ----------
  function renderBrand() {
    const brand = $("brand");
    brand.replaceChildren();
    if (b.logo) {
      const img = el("img");
      img.src = b.logo;
      img.alt = tr(T.name);
      brand.append(img);
    } else {
      const words = (T.name.en || T.name.ar || "").split(/\s+/).filter((w) => /^[A-Za-z]/.test(w));
      brand.append(el("span", "monogram", words.slice(0, 2).map((w) => w[0]).join("").toUpperCase() || "✦"));
    }
  }

  function card(item) {
    const c = el("article", "card");
    const media = el("div", "media");
    if (item.image) {
      const img = el("img");
      img.loading = "lazy";
      img.src = item.image;
      img.alt = "";
      media.append(img);
    }
    const price = fmtPrice(item);
    if (price) {
      const tag = el("span", "price-tag", price.main + " ");
      if (price.unit) tag.append(el("small", null, price.unit));
      media.append(tag);
    }
    const body = el("div", "body");
    body.append(el("h3", null, tr(item.title)));
    if (item.description) body.append(el("p", null, tr(item.description)));
    const actions = el("div", "actions");
    const ask = el("button", "btn", s().ask);
    ask.type = "button";
    ask.onclick = () => openChat({ text: s().tellMe(tr(item.title)) });
    actions.append(ask);
    if (item.department) {
      const req = el("button", "btn solid", s().request);
      req.type = "button";
      req.onclick = () => openChat({ text: s().wantRequest(tr(item.title)), action: `handoff:${item.department}` });
      actions.append(req);
    }
    body.append(actions);
    c.append(media, body);
    return c;
  }

  function renderLanding() {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
    document.title = tr(T.name);
    renderBrand();
    $("eyebrow").textContent = s().eyebrow;
    $("name").textContent = tr(T.name);
    $("tagline").textContent = tr(T.tagline);
    $("ctaLabel").textContent = s().cta;
    for (const id of ["langToggle", "langToggle2"]) {
      $(id).textContent = s().langLabel;
      $(id).hidden = langs.length < 2;
    }
    const quick = $("quick");
    const sections = $("sections");
    quick.replaceChildren();
    sections.replaceChildren();
    const cats = Object.keys(CATALOG.categories).concat(
      [...new Set(CATALOG.items.map((i) => i.category))].filter((c) => !(c in CATALOG.categories)),
    );
    for (const cat of cats) {
      const items = CATALOG.items.filter((i) => i.category === cat);
      if (!items.length) continue;
      const label = tr(CATALOG.categories[cat]) || cat;
      const a = el("a", null, label);
      a.href = `#sec-${cat}`;
      quick.append(a);
      const sec = el("section", "section");
      sec.id = `sec-${cat}`;
      sec.append(el("h2", null, label));
      const rail = el("div", "rail");
      items.forEach((i) => rail.append(card(i)));
      sec.append(rail);
      sections.append(sec);
    }
    quick.hidden = !quick.children.length;
    renderContact();
    $("footer").textContent = `${tr(T.name)} · ${s().powered}`;
    // chat chrome
    $("chatName").textContent = tr(T.name);
    $("chatStatusText").textContent = s().online;
    $("input").placeholder = s().placeholder;
    $("disclaimer").textContent = s().disclaimer;
    $("closeChat").setAttribute("aria-label", s().close);
    $("send").setAttribute("aria-label", s().send);
  }

  function renderContact() {
    const box = $("contact");
    box.replaceChildren();
    const c = T.contact || {};
    box.append(el("h2", null, s().contact));
    if (c.phone) {
      const a = el("a", null, `☎  ${c.phone}`);
      a.href = `tel:${c.phone.replace(/[^\d+]/g, "")}`;
      a.dir = "ltr";
      box.append(a);
    }
    if (c.email) {
      const a = el("a", null, `✉  ${c.email}`);
      a.href = `mailto:${c.email}`;
      box.append(a);
    }
    const btn = el("button", "btn", s().talk);
    btn.type = "button";
    btn.onclick = () => openChat({ text: s().talk, action: "handoff" });
    box.append(btn);
  }

  // ---------- chat ----------
  const messages = $("messages");
  const scrollDown = () => { messages.scrollTop = messages.scrollHeight; };

  function bubble(kind, text) {
    const m = el("div", `msg ${kind}`);
    if (text != null) m.textContent = text;
    messages.append(m);
    scrollDown();
    return m;
  }

  function setChips(actions) {
    const box = $("chips");
    box.replaceChildren();
    for (const a of actions || []) {
      const c = el("button", `chip ${a.type}`, a.label);
      c.type = "button";
      c.onclick = () => {
        if (a.type === "url") window.open(a.value, "_blank", "noopener");
        else if (a.type === "handoff") send(a.label, a.value);
        else send(a.value || a.label);
      };
      box.append(c);
    }
  }

  function startChips() {
    const cats = Object.keys(CATALOG.categories).slice(0, 4);
    const chips = cats.map((c) => ({ label: tr(CATALOG.categories[c]), type: "message", value: tr(CATALOG.categories[c]) }));
    chips.push({ label: s().talk, type: "handoff", value: "handoff" });
    setChips(chips);
  }

  function greet() {
    if (greeted) return;
    greeted = true;
    bubble("bot", tr(T.greeting));
    startChips();
  }

  function miniCards(ids) {
    const items = ids.map((id) => itemsById[id]).filter(Boolean);
    if (!items.length) return;
    const row = el("div", "mini-cards");
    for (const item of items) {
      const c = el("button", "mini-card");
      c.type = "button";
      if (item.image) {
        const img = el("img");
        img.src = item.image;
        img.alt = "";
        c.append(img);
      }
      const d = el("div");
      d.append(el("strong", null, tr(item.title)));
      const price = fmtPrice(item);
      if (price) d.append(el("span", null, `${price.main} ${price.unit}`));
      c.append(d);
      c.onclick = () => send(s().tellMe(tr(item.title)));
      row.append(c);
    }
    messages.append(row);
  }

  function finish(bot, data) {
    if (data.handoff && data.handoff.reference) {
      bot.append(el("br"));
      bot.append(el("span", "ref-badge", `${s().reference}: ${data.handoff.reference}`));
    }
    if (data.catalog_items && data.catalog_items.length) miniCards(data.catalog_items);
    if (DEBUG && data.sources && data.sources.length) {
      const src = el("div", "sources");
      src.append(el("b", null, `${s().sources}: `));
      src.append(document.createTextNode(
        data.sources.filter((x) => x.cited).map((x) => x.section || x.source).join(" · ") || "—",
      ));
      messages.append(src);
    }
    setChips(data.suggested_actions);
    scrollDown();
  }

  async function send(text, action) {
    text = (text || "").trim();
    if (busy || (!text && !action)) return;
    busy = true;
    $("send").disabled = true;
    setChips([]);
    if (text) bubble("user", text);
    const bot = bubble("bot");
    bot.innerHTML = '<span class="typing"><i></i><i></i><i></i></span>';
    let received = "";
    try {
      const resp = await fetch(`/api/v1/${T.id}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, session_id: sessionId, language: lang, stream: true, action: action || null }),
      });
      if (resp.status === 429) throw new Error("busy");
      if (!resp.ok || !resp.body) throw new Error("net");
      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";
      let done = null;
      for (;;) {
        const { value, done: end } = await reader.read();
        if (end) break;
        buf += decoder.decode(value, { stream: true });
        let idx;
        while ((idx = buf.indexOf("\n\n")) !== -1) {
          const block = buf.slice(0, idx);
          buf = buf.slice(idx + 2);
          const ev = /^event: (.*)$/m.exec(block);
          const dataLine = /^data: (.*)$/m.exec(block);
          if (!ev || !dataLine) continue;
          const data = JSON.parse(dataLine[1]);
          if (ev[1] === "token") {
            if (!received) bot.textContent = "";
            received += data.t;
            bot.textContent = received.replace(/^\s+/, "");
            scrollDown();
          } else if (ev[1] === "done") {
            done = data;
          } else if (ev[1] === "error") {
            throw new Error("net");
          }
        }
      }
      if (!done) throw new Error("net");
      bot.textContent = done.answer;
      finish(bot, done);
    } catch (err) {
      bot.classList.add("error");
      bot.textContent = err.message === "busy" ? s().errBusy : s().errNet;
      startChips();
    } finally {
      busy = false;
      $("send").disabled = false;
    }
  }

  // ---------- open / close ----------
  const chat = $("chat");
  function openChat(opts = {}) {
    chat.hidden = false;
    $("fab").classList.add("hide");
    document.body.style.overflow = "hidden";
    if (!EMBED && location.hash !== "#chat") history.pushState({ chat: true }, "", "#chat");
    greet();
    if (opts.text || opts.action) send(opts.text, opts.action);
    setTimeout(() => $("input").focus({ preventScroll: true }), 60);
  }
  function closeChat(fromHistory) {
    if (EMBED) {
      parent.postMessage({ type: "concierge:close" }, "*");
      return;
    }
    chat.hidden = true;
    $("fab").classList.remove("hide");
    document.body.style.overflow = "";
    if (!fromHistory && location.hash === "#chat") history.back();
  }
  window.addEventListener("popstate", () => { if (!chat.hidden && location.hash !== "#chat") closeChat(true); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !chat.hidden) closeChat(); });

  function toggleLang() {
    lang = langs[(langs.indexOf(lang) + 1) % langs.length];
    store.set(`concierge:${T.id}:lang`, lang);
    renderLanding();
    if (EMBED) parent.postMessage({ type: "concierge:lang", lang }, "*");
  }

  // ---------- wire up ----------
  $("openChat").onclick = () => openChat();
  $("fab").onclick = () => openChat();
  $("closeChat").onclick = () => closeChat();
  $("langToggle").onclick = toggleLang;
  $("langToggle2").onclick = toggleLang;
  const input = $("input");
  const grow = () => { input.style.height = "auto"; input.style.height = `${Math.min(input.scrollHeight, 120)}px`; };
  input.addEventListener("input", grow);
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("composer").requestSubmit(); }
  });
  $("composer").addEventListener("submit", (e) => {
    e.preventDefault();
    const text = input.value;
    input.value = "";
    grow();
    send(text);
  });

  // Public hooks for other front ends on the same page (e.g. a voice/avatar layer).
  window.Concierge = { open: openChat, close: closeChat, send, get language() { return lang; } };

  renderLanding();
  if (EMBED) {
    document.body.classList.add("embed");
    openChat();
  } else if (location.hash === "#chat") {
    history.replaceState(null, "", location.pathname + location.search);
    openChat();
  }
})();
