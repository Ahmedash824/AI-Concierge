/* AI Concierge — admin panel (vanilla JS, no build step). All text rendered via textContent. */
(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
  const STATUS_LABEL = { new: "New", in_progress: "In progress", done: "Done", cancelled: "Cancelled" };

  const state = { tenant: null, meta: null, detail: null, catalog: null, config: null, dirty: { catalog: false, config: false }, poll: null };

  // ---------- helpers ----------
  function h(tag, attrs = {}, ...children) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k === "class") el.className = v;
      else if (k === "text") el.textContent = v;
      else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else if (k === "dataset") Object.assign(el.dataset, v);
      else el.setAttribute(k, v === true ? "" : v);
    }
    for (const c of children.flat()) if (c != null && c !== false) el.append(c instanceof Node ? c : document.createTextNode(String(c)));
    return el;
  }

  async function api(path, { method = "GET", json, form } = {}) {
    const opts = { method, headers: {}, credentials: "same-origin" };
    if (method !== "GET") opts.headers["X-Concierge-Admin"] = "1";
    if (json !== undefined) { opts.headers["Content-Type"] = "application/json"; opts.body = JSON.stringify(json); }
    if (form) opts.body = form;
    const r = await fetch(`/api/admin${path}`, opts);
    if (r.status === 401 && path !== "/login") { showLogin(); throw new Error("Please sign in again."); }
    const body = (r.headers.get("content-type") || "").includes("json") ? await r.json() : await r.text();
    if (!r.ok) throw new Error((body && body.detail) || `Request failed (${r.status})`);
    return body;
  }

  let toastTimer;
  function toast(msg, bad = false) {
    const t = $("#toast");
    t.textContent = msg;
    t.className = "toast" + (bad ? " bad" : "");
    t.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (t.hidden = true), bad ? 6000 : 2800);
  }
  const fail = (e) => toast(e.message || String(e), true);

  const fmtNum = (n) => (n == null ? "—" : new Intl.NumberFormat().format(n));
  const fmtDate = (iso) => (iso ? new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "");
  const tenantPath = () => `/tenants/${encodeURIComponent(state.tenant)}`;
  const loc = (t, lang = "en") => (t ? t[lang] || t.en || t.ar || "" : "");
  const assetUrl = (p) => (!p ? "" : /^(https?:)?\//.test(p) ? p : `/t/${state.tenant}/${p}`);

  // ---------- tooltip ----------
  const tip = $("#tip");
  function attachTip(el, text) {
    el.addEventListener("mousemove", (e) => {
      tip.textContent = text;
      tip.hidden = false;
      tip.style.left = Math.min(e.clientX + 12, innerWidth - tip.offsetWidth - 8) + "px";
      tip.style.top = e.clientY - 34 + "px";
    });
    el.addEventListener("mouseleave", () => (tip.hidden = true));
    el.setAttribute("aria-label", text);
    el.tabIndex = 0;
  }

  // ---------- auth ----------
  function showLogin() {
    $("#app").hidden = true;
    $("#login").hidden = false;
    $("#login-form input").focus();
  }

  $("#login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    $("#login-error").textContent = "";
    try {
      await api("/login", { method: "POST", json: { password: e.target.password.value } });
      e.target.reset();
      await boot();
    } catch (err) {
      $("#login-error").textContent = err.message;
    }
  });

  $("#logout").addEventListener("click", async () => {
    await api("/logout", { method: "POST" }).catch(() => {});
    showLogin();
  });

  // ---------- navigation ----------
  function showTab(name) {
    $$("#tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
    $$("[data-panel]").forEach((p) => (p.hidden = p.dataset.panel !== name));
    history.replaceState(null, "", `#${name}`);
    loaders[name]?.().catch(fail);
  }
  $$("#tabs button").forEach((b) => b.addEventListener("click", () => {
    if ((state.dirty.catalog || state.dirty.config) && !confirm("You have unsaved changes. Leave this tab?")) return;
    state.dirty.catalog = state.dirty.config = false;
    showTab(b.dataset.tab);
  }));
  window.addEventListener("beforeunload", (e) => {
    if (state.dirty.catalog || state.dirty.config) e.preventDefault();
  });

  async function boot() {
    try {
      state.meta = await api("/me");
    } catch (e) {
      if (/disabled/.test(e.message)) {
        $("#login").hidden = false;
        $("#login-error").textContent = e.message;
        $("#login-form button").disabled = true;
        return;
      }
      return showLogin();
    }
    $("#login").hidden = true;
    $("#app").hidden = false;
    const tenants = await api("/tenants");
    const sel = $("#tenant");
    sel.replaceChildren(...tenants.map((t) => h("option", { value: t.id, text: t.error ? `${t.id} (error)` : loc(t.name) })));
    const saved = localStorage.getItem("concierge-admin-tenant");
    sel.value = tenants.some((t) => t.id === saved) ? saved : tenants[0]?.id;
    sel.onchange = () => selectTenant(sel.value);
    // status filter options
    const st = $('#req-filters [name="status"]');
    st.replaceChildren(h("option", { value: "", text: "All statuses" }), ...state.meta.statuses.map((s) => h("option", { value: s, text: STATUS_LABEL[s] || s })));
    await selectTenant(sel.value);
  }

  async function selectTenant(id) {
    state.tenant = id;
    localStorage.setItem("concierge-admin-tenant", id);
    $("#open-guest").href = `/t/${id}`;
    state.detail = await api(tenantPath());
    state.config = structuredClone(state.detail.config);
    state.catalog = structuredClone(state.detail.catalog);
    document.documentElement.style.setProperty("--primary", state.config.branding?.primary_color || "#1f3a5f");
    const dsel = $('#req-filters [name="department"]');
    dsel.replaceChildren(h("option", { value: "", text: "All teams" }), ...state.config.departments.map((d) => h("option", { value: d.id, text: loc(d.name) })));
    const tab = (location.hash || "#overview").slice(1);
    showTab($(`#tabs [data-tab="${tab}"]`) ? tab : "overview");
  }

  // ---------- overview ----------
  async function loadOverview() {
    const s = await api(`${tenantPath()}/stats?days=${$("#stats-days").value}`);
    const t = s.totals;
    const kpis = [
      ["Messages", fmtNum(t.messages)],
      ["Conversations", fmtNum(t.conversations)],
      ["Answered", t.answer_rate == null ? "—" : Math.round(t.answer_rate * 100) + "%"],
      ["Requests", fmtNum(t.requests)],
      ["Open requests", fmtNum(t.open_requests)],
      ["First reply (median)", t.median_first_token_ms == null ? "—" : (t.median_first_token_ms / 1000).toFixed(1) + " s"],
    ];
    $("#kpis").replaceChildren(...kpis.map(([l, v]) => h("div", { class: "kpi" }, h("div", { class: "label", text: l }), h("div", { class: "value", text: v }))));
    setOpenCount(t.open_requests);
    renderDayChart(s.per_day);
    renderDeptBars(s.handoffs_per_department);
    $("#top-questions").replaceChildren(
      ...(s.top_questions.length ? s.top_questions.map((q) => h("li", {}, h("bdi", { text: q.question }), h("span", { class: "count", text: `×${q.count}` }))) : [h("p", { class: "empty", text: "No questions yet." })])
    );
    $("#unanswered").replaceChildren(
      ...(s.unanswered_questions.length
        ? s.unanswered_questions.map((q) => h("li", {}, h("bdi", { text: q.question }), h("span", { class: "count", text: fmtDate(q.at) })))
        : [h("p", { class: "empty", text: "Nothing unanswered — nice." })])
    );
  }
  $("#stats-days").addEventListener("change", () => loadOverview().catch(fail));

  function niceMax(v) {
    if (v <= 4) return 4;
    const p = 10 ** Math.floor(Math.log10(v));
    return [1, 2, 2.5, 5, 10].map((m) => m * p).find((m) => m >= v);
  }

  function renderDayChart(days) {
    const el = $("#chart-days");
    const total = days.reduce((a, d) => a + d.messages, 0);
    if (!total) return el.replaceChildren(h("p", { class: "empty", text: "No messages in this period yet." }));
    const max = niceMax(Math.max(...days.map((d) => d.messages)));
    const every = Math.ceil(days.length / Math.max(3, Math.floor(el.clientWidth / 90)));
    const grid = [0.5, 1].map((f) => h("div", { class: "gridline", style: `bottom:calc(22px + ${f} * (100% - 22px))` }, h("span", { text: fmtNum(max * f) })));
    const cols = days.map((d, i) => {
      const date = new Date(d.date + "T00:00:00");
      const label = date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
      const col = h("div", { class: "col" }, h("div", { class: "bar", style: `height:${(d.messages / max) * 100}%` }));
      if (i % every === 0) col.append(h("span", { class: "tick", text: label }));
      attachTip(col, `${label}: ${d.messages} messages · ${d.conversations} conversations`);
      return col;
    });
    el.replaceChildren(...grid, ...cols);
  }

  function renderDeptBars(counts) {
    const el = $("#chart-depts");
    const names = Object.fromEntries(state.config.departments.map((d) => [d.id, loc(d.name)]));
    const rows = Object.entries(counts).sort((a, b) => b[1] - a[1]);
    if (!rows.length) return el.replaceChildren(h("p", { class: "empty", text: "No requests in this period yet." }));
    const max = rows[0][1];
    el.replaceChildren(
      ...rows.map(([id, n]) => {
        const row = h("div", { class: "hbar" }, h("span", { text: names[id] || id }), h("div", { class: "track" }, h("div", { class: "fill", style: `width:${(n / max) * 100}%` })), h("span", { class: "n", text: n }));
        attachTip(row, `${names[id] || id}: ${n} requests`);
        return row;
      })
    );
  }

  function setOpenCount(n) {
    const pill = $("#open-count");
    pill.hidden = !n;
    pill.textContent = n;
  }

  // ---------- requests ----------
  async function loadRequests() {
    const params = new URLSearchParams([...new FormData($("#req-filters"))].filter(([, v]) => v));
    const rows = await api(`${tenantPath()}/requests?${params}`);
    const names = Object.fromEntries(state.config.departments.map((d) => [d.id, loc(d.name)]));
    $("#requests").replaceChildren(
      ...(rows.length
        ? rows.map((r) => {
            const sel = h("select", { "aria-label": "Status" }, ...state.meta.statuses.map((s) => h("option", { value: s, text: STATUS_LABEL[s] || s })));
            sel.value = r.status;
            const badge = h("span", { class: `status ${r.status}`, text: STATUS_LABEL[r.status] || r.status });
            sel.addEventListener("change", async () => {
              try {
                const upd = await api(`${tenantPath()}/requests/${encodeURIComponent(r.reference)}`, { method: "PATCH", json: { status: sel.value } });
                badge.className = `status ${upd.status}`;
                badge.textContent = STATUS_LABEL[upd.status];
                toast(`${r.reference} → ${STATUS_LABEL[upd.status]}`);
              } catch (e) { fail(e); sel.value = r.status; }
            });
            const fields = Object.entries(r.fields || {});
            const notes = [];
            if (r.notified_email) notes.push("email sent");
            if (r.notified_webhook) notes.push("webhook delivered");
            if (r.notify_error) notes.push(`⚠ ${r.notify_error}`);
            return h("article", { class: "row" },
              h("div", { class: "row-head" },
                h("div", {}, h("strong", { text: r.reference }), " ", h("span", { class: "muted small", text: `· ${names[r.department] || r.department} · ${fmtDate(r.created_at)}` })),
                h("div", { class: "actions" }, badge, sel)),
              h("dl", { class: "kv" }, ...fields.flatMap(([k, v]) => [h("dt", { text: k.replace("_", " ") }), h("dd", { text: v })])),
              notes.length ? h("div", { class: "muted small", text: notes.join(" · ") }) : null);
          })
        : [h("p", { class: "empty", text: "No requests match these filters." })])
    );
  }
  $("#req-filters").addEventListener("change", () => loadRequests().catch(fail));

  // ---------- conversations ----------
  async function loadConversations() {
    const params = new URLSearchParams([...new FormData($("#conv-filters"))].filter(([, v]) => v));
    const rows = await api(`${tenantPath()}/conversations?${params}`);
    $("#conversations").replaceChildren(
      ...(rows.length
        ? rows.map((c) => {
            const btn = h("button", { class: "row clickable", type: "button" },
              h("div", { class: "row-head" }, h("strong", { text: fmtDate(c.last_at) }), h("span", { class: "muted small", text: `${c.turns} msg · ${(c.language || "").toUpperCase()}` })),
              h("div", { dir: "auto", text: c.first_question }),
              c.unanswered ? h("div", { class: "flag small", text: `${c.unanswered} unanswered` }) : null);
            btn.addEventListener("click", () => {
              $$("#conversations .clickable").forEach((b) => b.classList.remove("active"));
              btn.classList.add("active");
              showTranscript(c.session_id).catch(fail);
            });
            return btn;
          })
        : [h("p", { class: "empty", text: "No conversations in this period." })])
    );
  }
  $("#conv-filters").addEventListener("change", () => loadConversations().catch(fail));

  async function showTranscript(sid) {
    const turns = await api(`${tenantPath()}/conversations/${encodeURIComponent(sid)}`);
    const el = $("#transcript");
    el.replaceChildren(
      h("h3", { text: `Session ${sid.slice(0, 8)}…` }),
      ...turns.map((t) => {
        const meta = [fmtDate(t.at)];
        if (t.first_token_ms != null) meta.push(`first token ${(t.first_token_ms / 1000).toFixed(1)}s`);
        if (t.tokens) meta.push(`${t.tokens} tokens`);
        if (t.handoff_department) meta.push(`→ ${t.handoff_department}`);
        return h("div", { class: "turn" },
          h("div", { class: "bubble q", dir: "auto", text: t.question }),
          h("div", { class: "bubble a", dir: "auto", text: t.answer }),
          h("div", { class: "meta" }, meta.join(" · "), t.answered ? "" : h("span", { class: "flag", text: " · unanswered" })));
      })
    );
    if (innerWidth < 1000) el.scrollIntoView({ behavior: "smooth" });
  }

  // ---------- form helpers ----------
  function input(label, value, onInput, attrs = {}) {
    const el = h(attrs.multiline ? "textarea" : "input", { ...attrs, multiline: null, value: attrs.multiline ? null : value ?? "" });
    if (attrs.multiline) el.value = value ?? "";
    el.addEventListener("input", () => onInput(el.type === "number" ? (el.value === "" ? null : Number(el.value)) : el.value));
    return h("label", { class: attrs.full ? "full" : null }, label, el);
  }
  function localized(label, obj, set, opts = {}) {
    const cur = obj || {};
    const update = (lang) => (v) => {
      const next = { ...(obj || {}), [lang]: v || undefined };
      if (!next.en) delete next.en;
      if (!next.ar) delete next.ar;
      obj = Object.keys(next).length ? next : null;
      set(obj);
    };
    return [
      input(`${label} (English)`, cur.en, update("en"), { multiline: opts.multiline, full: opts.multiline }),
      input(`${label} (Arabic)`, cur.ar, update("ar"), { multiline: opts.multiline, full: opts.multiline, dir: "rtl", class: "ar" }),
    ];
  }
  const csv = (arr) => (arr || []).join(", ");
  const uncsv = (s) => s.split(/[,،\n]/).map((x) => x.trim()).filter(Boolean);

  function markDirty(which) {
    state.dirty[which] = true;
    $(which === "catalog" ? "#save-catalog" : "#save-config").disabled = false;
  }

  async function uploadImage(file) {
    const form = new FormData();
    form.append("file", file);
    return api(`${tenantPath()}/assets`, { method: "POST", form });
  }

  function imageField(label, value, set) {
    const img = h("img", { src: assetUrl(value) || null, alt: "" });
    const path = h("input", { value: value || "", placeholder: "assets/photo.jpg or https://…" });
    path.addEventListener("input", () => { set(path.value || null); img.src = assetUrl(path.value); });
    const file = h("input", { type: "file", accept: "image/*", hidden: true });
    file.addEventListener("change", async () => {
      if (!file.files[0]) return;
      try {
        const res = await uploadImage(file.files[0]);
        path.value = res.path;
        img.src = res.url;
        set(res.path);
        toast("Image uploaded");
      } catch (e) { fail(e); }
    });
    return h("div", { class: "full" }, h("label", {}, label), h("div", { class: "img-field" }, img, path, file, h("button", { class: "btn sm", type: "button", onclick: () => file.click(), text: "Upload" })));
  }

  // ---------- catalog ----------
  function loadCatalog() {
    renderCategories();
    renderItems();
    $("#save-catalog").disabled = !state.dirty.catalog;
    return Promise.resolve();
  }

  function renderCategories() {
    const cats = state.catalog.categories;
    $("#categories").replaceChildren(
      ...Object.entries(cats).map(([id, name]) => {
        let currentId = id;
        const row = h("div", { class: "cat-row" });
        const idInput = input("Id", id, (v) => {
          const entries = Object.entries(state.catalog.categories).map(([k, val]) => (k === currentId ? [v, val] : [k, val]));
          state.catalog.categories = Object.fromEntries(entries);
          state.catalog.items.forEach((it) => { if (it.category === currentId) it.category = v; });
          currentId = v;
          markDirty("catalog");
        });
        const [en, ar] = localized("Name", name, (v) => { state.catalog.categories[currentId] = v; markDirty("catalog"); });
        const del = h("button", { class: "btn sm danger", type: "button", text: "Remove", onclick: () => {
          if (state.catalog.items.some((i) => i.category === currentId)) return toast("Move or delete the items in this category first.", true);
          delete state.catalog.categories[currentId];
          markDirty("catalog");
          renderCategories();
        } });
        row.append(idInput, en, ar, del);
        return row;
      })
    );
  }
  $("#add-category").addEventListener("click", () => {
    let n = 1;
    while (state.catalog.categories[`category-${n}`]) n++;
    state.catalog.categories[`category-${n}`] = { en: "New category" };
    markDirty("catalog");
    renderCategories();
  });

  function renderItems(openId) {
    const tpl = $("#tpl-item");
    const cats = state.catalog.categories;
    $("#items").replaceChildren(
      ...state.catalog.items.map((item, idx) => {
        const node = tpl.content.firstElementChild.cloneNode(true);
        const refresh = () => {
          $(".title", node).textContent = loc(item.title) || item.id;
          const price = item.price_from != null ? ` · from ${fmtNum(item.price_from)} ${item.currency || ""}` : "";
          $(".meta", node).textContent = `${loc(cats[item.category]) || item.category}${price}`;
          const t = $(".thumb", node);
          t.src = assetUrl(item.image) || "data:,";
        };
        refresh();
        if (item.id === openId) node.open = true;
        const set = (k) => (v) => { if (v === null || v === "" || (Array.isArray(v) && !v.length)) delete item[k]; else item[k] = v; markDirty("catalog"); refresh(); };
        const catSel = h("select", {}, ...Object.entries(cats).map(([id, n]) => h("option", { value: id, text: loc(n) || id })));
        catSel.value = item.category;
        catSel.addEventListener("change", () => set("category")(catSel.value));
        const deptSel = h("select", {}, h("option", { value: "", text: "— none —" }), ...state.config.departments.map((d) => h("option", { value: d.id, text: loc(d.name) })));
        deptSel.value = item.department || "";
        deptSel.addEventListener("change", () => set("department")(deptSel.value || null));
        const body = $(".item-body", node);
        body.append(
          h("div", { class: "fields" },
            input("Id (unique, no spaces)", item.id, set("id")),
            h("label", {}, "Category", catSel),
            ...localized("Title", item.title, set("title")),
            ...localized("Description", item.description, set("description"), { multiline: true }),
            input("Price from", item.price_from, set("price_from"), { type: "number", min: 0, step: "any" }),
            input("Currency", item.currency, set("currency"), { placeholder: "EGP" }),
            ...localized("Price unit", item.price_unit, set("price_unit")),
            h("label", {}, "Team that handles requests", deptSel),
            input("Tags (comma separated)", csv(item.tags), (v) => set("tags")(uncsv(v))),
            imageField("Image", item.image, set("image"))),
          h("div", { class: "actions" },
            h("button", { class: "btn sm", type: "button", text: "Duplicate", onclick: () => {
              const copy = structuredClone(item);
              copy.id = `${item.id}-copy`;
              state.catalog.items.splice(idx + 1, 0, copy);
              markDirty("catalog");
              renderItems(copy.id);
            } }),
            h("button", { class: "btn sm danger", type: "button", text: "Delete item", onclick: () => {
              if (!confirm(`Delete "${loc(item.title) || item.id}"?`)) return;
              state.catalog.items.splice(idx, 1);
              markDirty("catalog");
              renderItems();
            } }))
        );
        return node;
      })
    );
  }

  $("#add-item").addEventListener("click", () => {
    const cat = Object.keys(state.catalog.categories)[0];
    if (!cat) return toast("Add a category first.", true);
    const id = `item-${Date.now().toString(36)}`;
    state.catalog.items.unshift({ id, category: cat, title: { en: "New item" } });
    markDirty("catalog");
    renderItems(id);
  });

  $("#save-catalog").addEventListener("click", async () => {
    const btn = $("#save-catalog");
    btn.disabled = true;
    try {
      const res = await api(`${tenantPath()}/catalog`, { method: "PUT", json: state.catalog });
      state.dirty.catalog = false;
      toast(`Saved ${res.items} items — updating the assistant…`);
      watchJob();
    } catch (e) { fail(e); btn.disabled = false; }
  });

  // ---------- business & departments ----------
  function loadBusiness() {
    renderConfig();
    $("#save-config").disabled = !state.dirty.config;
    return Promise.resolve();
  }

  function renderConfig() {
    const c = state.config;
    const set = (obj, k) => (v) => { if (v === null || v === "" || (Array.isArray(v) && !v.length)) delete obj[k]; else obj[k] = v; markDirty("config"); };
    c.branding = c.branding || {};
    c.contact = c.contact || {};
    const color = (label, key) => {
      const el = h("input", { type: "color", value: c.branding[key] || "#000000" });
      el.addEventListener("input", () => set(c.branding, key)(el.value.toUpperCase()));
      return h("label", {}, label, el);
    };
    const langChecks = h("div", { class: "checks" }, ...["en", "ar"].map((l) => {
      const cb = h("input", { type: "checkbox", checked: c.languages.includes(l) });
      cb.addEventListener("change", () => { c.languages = ["en", "ar"].filter((x) => (x === l ? cb.checked : c.languages.includes(x))); markDirty("config"); });
      return h("label", {}, cb, l === "en" ? "English" : "العربية");
    }));
    const defLang = h("select", {}, h("option", { value: "en", text: "English" }), h("option", { value: "ar", text: "العربية" }));
    defLang.value = c.default_language;
    defLang.addEventListener("change", () => set(c, "default_language")(defLang.value));
    const defDept = h("select", {}, h("option", { value: "", text: "— none —" }), ...c.departments.map((d) => h("option", { value: d.id, text: loc(d.name) })));
    defDept.value = c.default_department || "";
    defDept.addEventListener("change", () => set(c, "default_department")(defDept.value || null));

    const contactRows = h("div", { class: "fields" }, ...Object.entries(c.contact).map(([k, v]) => input(k[0].toUpperCase() + k.slice(1), v, set(c.contact, k))));
    const addContact = h("button", { class: "btn sm", type: "button", text: "+ Contact field", onclick: () => {
      const key = (prompt("Field name (e.g. phone, email, address, instagram)") || "").trim().toLowerCase().replace(/\s+/g, "_");
      if (!key) return;
      c.contact[key] = "";
      markDirty("config");
      renderConfig();
    } });

    $("#config-form").replaceChildren(
      h("fieldset", {}, h("legend", { text: "Business" }),
        h("div", { class: "fields" },
          ...localized("Name", c.name, set(c, "name")),
          ...localized("Tagline", c.tagline, set(c, "tagline")),
          ...localized("Greeting", c.greeting, set(c, "greeting"), { multiline: true }),
          input("Assistant tone", c.tone, set(c, "tone"), { full: true }),
          h("label", {}, "Languages", langChecks),
          h("label", {}, "Default language", defLang),
          input("Timezone", c.timezone, set(c, "timezone"), { placeholder: "Africa/Cairo" }),
          h("label", {}, "Default team (when unsure)", defDept))),
      h("fieldset", {}, h("legend", { text: "Branding" }),
        h("div", { class: "fields" },
          h("div", { class: "actions" }, color("Primary", "primary_color"), color("Accent", "accent_color"), color("Background", "background_color")),
          h("span"),
          imageField("Logo", c.branding.logo, set(c.branding, "logo")),
          imageField("Hero image", c.branding.hero_image, set(c.branding, "hero_image")))),
      h("fieldset", {}, h("legend", { text: "Contact details (shown on the guest page)" }), contactRows, addContact),
      h("fieldset", {}, h("legend", { text: "Teams (where requests are sent)" }),
        h("div", { class: "stack" }, ...c.departments.map((d, i) => deptEditor(d, i))),
        h("button", { class: "btn sm", type: "button", style: "margin-top:12px", text: "+ Add team", onclick: () => {
          let n = 1;
          while (c.departments.some((d) => d.id === `team-${n}`)) n++;
          c.departments.push({ id: `team-${n}`, name: { en: "New team" }, keywords: [], channels: { email: [] }, required_fields: ["name", "phone"] });
          markDirty("config");
          renderConfig();
        } }))
    );
  }

  function deptEditor(d, idx) {
    const c = state.config;
    d.channels = d.channels || {};
    const set = (obj, k) => (v) => { if (v === null || v === "" || (Array.isArray(v) && !v.length)) delete obj[k]; else obj[k] = v; markDirty("config"); };
    const used = state.catalog.items.some((i) => i.department === d.id);
    const fieldChecks = h("div", { class: "checks" }, ...state.meta.fields.map((f) => {
      const cb = h("input", { type: "checkbox", checked: (d.required_fields || []).includes(f) });
      cb.addEventListener("change", () => {
        d.required_fields = state.meta.fields.filter((x) => (x === f ? cb.checked : (d.required_fields || []).includes(x)));
        markDirty("config");
      });
      return h("label", {}, cb, f.replace("_", " "));
    }));
    return h("details", { class: "card", open: idx === 0 ? null : null },
      h("summary", {}, h("strong", { text: loc(d.name) || d.id }), " ", h("span", { class: "muted small", text: `· ${(d.channels.email || []).join(", ") || "no email"}${d.channels.whatsapp ? " · WhatsApp" : ""}${d.channels.webhook ? " · webhook" : ""}` })),
      h("div", { class: "dept-body" },
        h("div", { class: "fields" },
          input("Id", d.id, (v) => {
            if (used) return toast("Catalog items use this team id; change them first.", true);
            if (c.default_department === d.id) c.default_department = v;
            set(d, "id")(v);
          }, { disabled: used }),
          h("span"),
          ...localized("Name", d.name, set(d, "name")),
          ...localized("Description", d.description, set(d, "description")),
          input("Keywords that route guests here (comma separated, any language)", csv(d.keywords), (v) => set(d, "keywords")(uncsv(v)), { full: true }),
          input("Email(s) for new requests", csv(d.channels.email), (v) => set(d.channels, "email")(uncsv(v)), { full: true, placeholder: "team@example.com" }),
          input("WhatsApp number (international)", d.channels.whatsapp, set(d.channels, "whatsapp"), { placeholder: "201001234567" }),
          input("Webhook URL (optional)", d.channels.webhook, set(d.channels, "webhook"), { placeholder: "https://…" }),
          h("label", { class: "full" }, "Details to collect before sending", fieldChecks)),
        h("div", { class: "actions" }, h("button", { class: "btn sm danger", type: "button", text: "Remove team", disabled: used, title: used ? "Catalog items still point to this team" : null, onclick: () => {
          if (!confirm(`Remove the ${loc(d.name)} team?`)) return;
          c.departments.splice(idx, 1);
          if (c.default_department === d.id) delete c.default_department;
          markDirty("config");
          renderConfig();
        } })))
    );
  }

  $("#save-config").addEventListener("click", async () => {
    const btn = $("#save-config");
    btn.disabled = true;
    try {
      const res = await api(`${tenantPath()}/config`, { method: "PUT", json: state.config });
      state.config = res.config;
      state.detail.config = structuredClone(res.config);
      state.dirty.config = false;
      toast("Saved — the guest page is updated.");
      const name = $(`#tenant option[value="${state.tenant}"]`);
      if (name) name.textContent = loc(res.config.name);
      renderConfig();
    } catch (e) { fail(e); btn.disabled = false; }
  });

  // ---------- knowledge ----------
  async function loadKnowledge() {
    const k = await api(`${tenantPath()}/knowledge`);
    $("#supported").textContent = `Drop files here or click — ${k.supported.join(", ")} · max 20 MB`;
    renderIndexStatus(k.index, k.job);
    $("#kfile-list").replaceChildren(
      ...(k.files.length
        ? k.files.map((f) => h("div", { class: "row file" },
            h("span", { class: "name", text: f.name }),
            h("span", { class: "muted small", text: `${(f.size / 1024).toFixed(f.size < 10240 ? 1 : 0)} KB · ${fmtDate(new Date(f.modified * 1000).toISOString())}` }),
            h("button", { class: "btn sm danger", type: "button", text: "Delete", onclick: async () => {
              if (!confirm(`Delete ${f.name}? Re-index afterwards to remove it from the assistant.`)) return;
              try { await api(`${tenantPath()}/knowledge/${f.name.split("/").map(encodeURIComponent).join("/")}`, { method: "DELETE" }); toast("Deleted — press Re-index to apply."); loadKnowledge(); } catch (e) { fail(e); }
            } })))
        : [h("p", { class: "empty", text: "No documents yet." })])
    );
    if (k.job?.status === "running") watchJob();
  }

  function renderIndexStatus(index, job) {
    const parts = [];
    if (index) {
      parts.push(h("span", {}, h("b", { text: fmtNum(index.chunks ?? 0) }), " passages indexed"));
      if (index.updated_at) parts.push(h("span", {}, "updated ", h("b", { text: fmtDate(index.updated_at) })));
      if (index.embedder) parts.push(h("span", { class: "muted", text: index.embedder }));
    }
    if (job) {
      const label = job.status === "running" ? "Re-indexing…" : job.status === "done" ? `Last run: ${job.summary}` : `Failed: ${job.summary}`;
      parts.push(h("span", { class: job.status === "error" ? "flag" : "", text: label }));
      for (const [src, err] of Object.entries(job.errors || {})) parts.push(h("span", { class: "flag", text: `${src}: ${err}` }));
    }
    $("#index-status").replaceChildren(...(parts.length ? parts : [h("span", { class: "muted", text: "Not indexed yet — press Re-index." })]));
    $("#reindex").disabled = $("#reindex-full").disabled = job?.status === "running";
  }

  function watchJob() {
    clearInterval(state.poll);
    state.poll = setInterval(async () => {
      try {
        const k = await api(`${tenantPath()}/knowledge`);
        if (!$('[data-panel="knowledge"]').hidden) renderIndexStatus(k.index, k.job);
        if (k.job?.status !== "running") {
          clearInterval(state.poll);
          if (k.job?.status === "done") toast("Assistant updated ✓");
          else if (k.job?.status === "error") toast(`Re-index failed: ${k.job.summary}`, true);
        }
      } catch { clearInterval(state.poll); }
    }, 1200);
  }

  async function reindex(full) {
    try {
      await api(`${tenantPath()}/reindex${full ? "?full=true" : ""}`, { method: "POST" });
      renderIndexStatus(null, { status: "running" });
      watchJob();
    } catch (e) { fail(e); }
  }
  $("#reindex").addEventListener("click", () => reindex(false));
  $("#reindex-full").addEventListener("click", () => confirm("Rebuild the whole index? This re-embeds every document.") && reindex(true));

  async function uploadKnowledge(files) {
    if (!files.length) return;
    const form = new FormData();
    for (const f of files) form.append("files", f);
    try {
      const res = await api(`${tenantPath()}/knowledge`, { method: "POST", form });
      toast(`Uploaded ${res.saved.join(", ")} — re-indexing…`);
      await loadKnowledge();
      reindex(false);
    } catch (e) { fail(e); }
  }
  $("#kfiles").addEventListener("change", (e) => { uploadKnowledge([...e.target.files]); e.target.value = ""; });
  const drop = $("#drop");
  drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); uploadKnowledge([...e.dataTransfer.files]); });

  // ---------- share ----------
  async function loadShare() {
    const info = await api(`${tenantPath()}/embed`);
    const base = `/api/admin${tenantPath()}`;
    $("#qr").src = `${base}/qr.svg?scale=8&t=${Date.now()}`;
    $("#qr-png").href = `${base}/qr.png?scale=16`;
    $("#qr-png").download = `${state.tenant}-qr.png`;
    $("#qr-svg").href = `${base}/qr.svg?scale=16`;
    $("#qr-svg").download = `${state.tenant}-qr.svg`;
    $("#guest-url").textContent = info.guest_url;
    $("#snippet").textContent = info.widget_snippet;
  }
  $("#copy-snippet").addEventListener("click", async () => {
    try { await navigator.clipboard.writeText($("#snippet").textContent); toast("Copied"); } catch { toast("Select the text and copy it manually.", true); }
  });

  const loaders = { overview: loadOverview, requests: loadRequests, conversations: loadConversations, catalog: loadCatalog, business: loadBusiness, knowledge: loadKnowledge, share: loadShare };

  boot().catch(fail);
})();
