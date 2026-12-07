/*! AI Concierge widget — add to any site:
 *  <script src="https://YOUR-HOST/widget.js" data-tenant="hotel-demo" async></script>
 *  Optional: data-lang="ar|en", data-position="left|right", data-color="#16324F", data-label="Chat with us"
 */
(function () {
  "use strict";
  var script = document.currentScript || document.querySelector("script[data-tenant][src*='widget.js']");
  if (!script || window.__conciergeWidget) return;
  window.__conciergeWidget = true;
  var tenant = script.getAttribute("data-tenant");
  if (!tenant) { console.warn("[concierge] data-tenant is required"); return; }
  var origin = new URL(script.src, location.href).origin;
  var lang = script.getAttribute("data-lang") || "";
  var left = script.getAttribute("data-position") === "left";
  var color = script.getAttribute("data-color");
  var label = script.getAttribute("data-label") || "";

  var host = document.createElement("div");
  host.id = "concierge-widget";
  var shadow = host.attachShadow ? host.attachShadow({ mode: "open" }) : host;
  var side = left ? "left" : "right";
  shadow.innerHTML =
    "<style>" +
    ":host{all:initial}" +
    ".btn{position:fixed;" + side + ":20px;bottom:20px;z-index:2147483000;height:58px;min-width:58px;padding:0 18px;" +
    "border:0;border-radius:29px;background:var(--c,#16324F);color:#fff;display:flex;align-items:center;gap:10px;" +
    "box-shadow:0 12px 28px rgba(0,0,0,.28);cursor:pointer;font:600 15px/1 system-ui,-apple-system,Segoe UI,sans-serif;transition:transform .2s}" +
    ".btn:hover{transform:translateY(-2px)}.btn svg{width:26px;height:26px;flex:none}.btn span:empty{display:none}" +
    ".panel{position:fixed;" + side + ":20px;bottom:92px;z-index:2147483000;width:400px;height:min(680px,calc(100vh - 120px));" +
    "border:0;border-radius:20px;overflow:hidden;box-shadow:0 24px 60px rgba(0,0,0,.28);background:#fff;display:none}" +
    ".panel.open{display:block;animation:up .22s ease-out}" +
    "@keyframes up{from{opacity:0;transform:translateY(16px)}to{opacity:1;transform:none}}" +
    "iframe{width:100%;height:100%;border:0;display:block}" +
    "@media (max-width:520px){.panel{left:0;right:0;bottom:0;top:0;width:100%;height:100%;border-radius:0}.panel.open + .btn{display:none}}" +
    "</style>" +
    '<div class="panel" part="panel"></div>' +
    '<button class="btn" part="button" type="button" aria-label="Chat">' +
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h16v11H8l-4 4z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg>' +
    "<span></span></button>";

  var panel = shadow.querySelector(".panel");
  var btn = shadow.querySelector(".btn");
  btn.querySelector("span").textContent = label;
  var iframe = null;

  function applyColor(c) { if (c) btn.style.setProperty("--c", c); }
  applyColor(color);
  if (!color) {
    fetch(origin + "/api/v1/" + encodeURIComponent(tenant) + "/config")
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (cfg) { if (cfg) applyColor(cfg.branding && cfg.branding.primary_color); })
      .catch(function () {});
  }

  function open() {
    if (!iframe) {
      iframe = document.createElement("iframe");
      iframe.title = "Chat";
      iframe.allow = "clipboard-write";
      iframe.src = origin + "/t/" + encodeURIComponent(tenant) + "?embed=1" + (lang ? "&lang=" + encodeURIComponent(lang) : "");
      panel.appendChild(iframe);
    }
    panel.classList.add("open");
    btn.setAttribute("aria-expanded", "true");
  }
  function close() {
    panel.classList.remove("open");
    btn.setAttribute("aria-expanded", "false");
  }
  btn.addEventListener("click", function () { panel.classList.contains("open") ? close() : open(); });
  window.addEventListener("message", function (e) {
    if (e.origin !== origin || !e.data || typeof e.data !== "object") return;
    if (e.data.type === "concierge:close") close();
  });
  window.ConciergeWidget = { open: open, close: close };

  (document.body || document.documentElement).appendChild(host);
})();
