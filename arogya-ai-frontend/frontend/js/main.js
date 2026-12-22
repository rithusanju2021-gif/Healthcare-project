/* ==========================================================================
   main.js — shared layout (header/footer), helpers, modals, toasts, chat store.
   Loaded on every page after api.js and language.js.
   ========================================================================== */
const PHC = (() => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const page = location.pathname.split("/").pop() || "index.html";
  const BRAND = "Arogya AI";

  /* ---------- Toasts ---------- */
  function toast(message, type = "info") {
    let stack = $(".toast-stack");
    if (!stack) { stack = document.createElement("div"); stack.className = "toast-stack"; stack.setAttribute("role", "status"); document.body.appendChild(stack); }
    const el = document.createElement("div");
    el.className = "toast " + type; el.textContent = message;
    stack.appendChild(el);
    setTimeout(() => el.remove(), 4500);
  }

  /* ---------- Modals ---------- */
  const lastFocus = new WeakMap();
  function openModal(backdrop) {
    lastFocus.set(backdrop, document.activeElement);
    backdrop.hidden = false;
    document.body.style.overflow = "hidden";
    const f = backdrop.querySelector("input,select,textarea,button:not([data-close-modal])") || backdrop.querySelector("button");
    f && f.focus();
  }
  function closeModal(backdrop) {
    backdrop.hidden = true;
    if (!$$(".modal-backdrop").some(m => !m.hidden)) document.body.style.overflow = "";
    const prev = lastFocus.get(backdrop); prev && prev.focus && prev.focus();
  }
  document.addEventListener("click", e => {
    const close = e.target.closest("[data-close-modal]");
    if (close) { closeModal(close.closest(".modal-backdrop")); return; }
    if (e.target.classList.contains("modal-backdrop")) closeModal(e.target);
  });
  document.addEventListener("keydown", e => {
    if (e.key === "Escape") $$(".modal-backdrop").filter(m => !m.hidden).forEach(closeModal);
  });

  /* Promise-based confirmation dialog */
  function confirmDialog({ title = "Are you sure?", message = "", confirmText = "Delete", danger = true } = {}) {
    return new Promise(resolve => {
      const wrap = document.createElement("div");
      wrap.className = "modal-backdrop"; wrap.hidden = true;
      wrap.innerHTML = `<div class="modal" role="alertdialog" aria-modal="true" aria-labelledby="cfTitle" aria-describedby="cfMsg" style="max-width:440px">
        <div class="modal-head"><h2 id="cfTitle">${esc(title)}</h2></div>
        <div class="modal-body"><p id="cfMsg" class="muted" style="margin:0">${esc(message)}</p></div>
        <div class="modal-foot"><button class="btn btn-secondary" data-act="no">Cancel</button>
        <button class="btn ${danger ? "btn-danger" : "btn-primary"}" data-act="yes">${esc(confirmText)}</button></div></div>`;
      document.body.appendChild(wrap);
      const done = v => { closeModal(wrap); wrap.remove(); resolve(v); };
      wrap.addEventListener("click", e => { const a = e.target.dataset.act; if (a) done(a === "yes"); else if (e.target === wrap) done(false); });
      wrap.addEventListener("keydown", e => { if (e.key === "Escape") done(false); });
      openModal(wrap);
      wrap.querySelector('[data-act="no"]').focus();
    });
  }

  /* ---------- Local chat store ---------- */
  const store = {
    all() { try { return JSON.parse(localStorage.getItem("phc_chats") || "[]"); } catch { return []; } },
    save(list) { localStorage.setItem("phc_chats", JSON.stringify(list.slice(0, 50))); },
    get(id) { return this.all().find(c => c.id === id); },
    upsert(chat) { this.save([chat, ...this.all().filter(c => c.id !== chat.id)]); },
    remove(id) { this.save(this.all().filter(c => c.id !== id)); }
  };

  const fmtDate = iso => { const d = new Date(iso); return isNaN(d) ? "" : d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }); };
  const fmtTime = iso => { const d = new Date(iso); return isNaN(d) ? "" : d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" }); };

  /* ---------- Header & Footer ---------- */
  const NAV = [
    ["index.html", "nav.home", "Home"],
    ["chatbot.html", "nav.chatbot", "AI Chatbot"],
    ["hospitals.html", "nav.hospitals", "Hospitals"],
    ["diseases.html", "nav.diseases", "Health Library"],
    ["prevention.html", "nav.prevention", "Prevention"],
  ];

  const PROTECTED_PAGES = ["dashboard.html", "history.html", "profile.html", "admin.html"];

  function authAreaHtml() {
    const user = Api.getUser();
    if (!Api.isLoggedIn()) {
      return `<a class="btn btn-ghost btn-sm" href="login.html" data-i18n="nav.login">Login</a>
              <a class="btn btn-primary btn-sm" href="register.html" data-i18n="nav.register">Register</a>`;
    }
    return `<a class="btn btn-ghost btn-sm" href="dashboard.html"${page === "dashboard.html" ? ' aria-current="page"' : ""}><i class="fa-solid fa-table-columns" aria-hidden="true"></i> Dashboard</a>
      <a class="btn btn-ghost btn-sm" href="history.html"${page === "history.html" ? ' aria-current="page"' : ""}><i class="fa-solid fa-clock-rotate-left" aria-hidden="true"></i> <span data-i18n="nav.history">History</span></a>
      <a class="user-chip" href="profile.html" title="Profile & settings"><i class="fa-solid fa-circle-user" aria-hidden="true"></i>${esc((user && user.name) || "Account")}</a>
      <button class="btn btn-secondary btn-sm" id="logoutBtn" type="button" data-i18n="nav.logout">Logout</button>`;
  }

  function buildHeader() {
    const host = $("#site-header"); if (!host) return;
    const links = NAV.map(([href, key, label]) => {
      const current = href === page;
      return `<li><a href="${href}"${current ? ' aria-current="page"' : ""} data-i18n="${key}">${label}</a></li>`;
    }).join("");
    const options = Object.entries(LANGUAGES).map(([c, l]) => `<option value="${c}">${l.native}</option>`).join("");
    host.innerHTML = `
      <a class="skip-link" href="#main">Skip to main content</a>
      <header class="site-header"><div class="container header-inner">
        <a class="brand" href="index.html" aria-label="${BRAND} home"><img src="assets/icons/logo.svg" alt="" width="36" height="36"><span class="brand-name">Arogya <span>AI</span></span></a>
        <button class="nav-toggle" type="button" aria-expanded="false" aria-controls="navPanel" aria-label="Open menu"><i class="fa-solid fa-bars" aria-hidden="true"></i></button>
        <div class="nav-panel" id="navPanel">
          <nav aria-label="Main navigation"><ul class="nav-list">${links}</ul></nav>
          <div class="header-actions">
            <label class="sr-only" for="headerLang">Language</label>
            <select id="headerLang" class="lang-select js-lang-select">${options}</select>
            <span id="authArea" class="header-actions">${authAreaHtml()}</span>
          </div>
        </div>
      </div></header>`;

    const toggle = $(".nav-toggle"), panel = $("#navPanel");
    const setOpen = open => {
      panel.classList.toggle("open", open);
      toggle.setAttribute("aria-expanded", open);
      toggle.setAttribute("aria-label", open ? "Close menu" : "Open menu");
      toggle.firstElementChild.className = open ? "fa-solid fa-xmark" : "fa-solid fa-bars";
    };
    toggle.addEventListener("click", () => setOpen(!panel.classList.contains("open")));
    panel.addEventListener("click", e => { if (e.target.closest("a")) setOpen(false); });
    document.addEventListener("keydown", e => { if (e.key === "Escape" && panel.classList.contains("open")) { setOpen(false); toggle.focus(); } });
    matchMedia("(min-width: 960px)").addEventListener("change", () => setOpen(false));

    bindLogout();
  }

  function bindLogout() {
    const btn = $("#logoutBtn");
    if (!btn) return;
    btn.addEventListener("click", async () => {
      try { await Api.logout(); } catch { /* clear locally even if backend unreachable */ }
      Api.clearSession();
      toast("You have been logged out.", "success");
      if (PROTECTED_PAGES.includes(page)) location.href = "login.html";
      else {
        $("#authArea").innerHTML = authAreaHtml();
        Lang.apply($("#authArea"));
      }
    });
  }

  function buildFooter() {
    const host = $("#site-footer"); if (!host) return;
    host.innerHTML = `<footer class="site-footer"><div class="container">
      <div class="footer-grid">
        <div>
          <a class="brand" href="index.html"><img src="assets/icons/logo.svg" alt="" width="36" height="36"><span class="brand-name">Arogya <span>AI</span></span></a>
          <p class="muted" style="margin-top:.8rem;max-width:34ch;font-size:.92rem">A public health awareness platform powered by verified health resources and hybrid AI in six Indian languages.</p>
        </div>
        <div>
          <h3>Explore</h3>
          <ul>
            <li><a href="index.html" data-i18n="nav.home">Home</a></li>
            <li><a href="chatbot.html" data-i18n="nav.chatbot">AI Chatbot</a></li>
            <li><a href="diseases.html">Health Awareness Library</a></li>
            <li><a href="prevention.html" data-i18n="nav.prevention">Prevention</a></li>
            <li><a href="about.html" data-i18n="nav.about">About</a></li>
          </ul>
        </div>
        <div>
          <h3>Account</h3>
          <ul>
            <li><a href="dashboard.html">User Dashboard</a></li>
            <li><a href="history.html" data-i18n="nav.history">History</a></li>
            <li><a href="profile.html">Profile &amp; Settings</a></li>
            <li><a href="verify.html">Verify Email / Phone</a></li>
            <li><a href="forgot-password.html">Forgot Password</a></li>
          </ul>
        </div>
        <div>
          <h3>Support &amp; Emergency</h3>
          <ul>
            <li><i class="fa-solid fa-envelope" aria-hidden="true"></i> <a href="mailto:${CONTACT_EMAIL}">${CONTACT_EMAIL}</a></li>
            <li><i class="fa-solid fa-phone" aria-hidden="true"></i> Emergency: <strong>112</strong> · Ambulance: <strong>108</strong></li>
            <li><i class="fa-solid fa-heart" aria-hidden="true"></i> Tele-MANAS: <strong>14416</strong></li>
            <li><span class="api-status" data-api-status><span class="dot"></span><span class="txt">Checking server…</span></span></li>
          </ul>
        </div>
      </div>
      <p class="footer-disclaimer" data-i18n="disclaimer">I am an AI-based public health awareness assistant, not a medical professional. My responses are for educational purposes and should not replace professional medical advice.</p>
      <div class="footer-bottom">
        <span>© ${new Date().getFullYear()} ${BRAND}. Public Health Awareness Platform.</span>
        <div class="footer-bottom-links">
          <a href="privacy.html">Privacy Policy</a>
          <a href="disclaimer.html">Medical Disclaimer</a>
          <a href="about.html#limitations">Limitations</a>
        </div>
      </div>
    </div></footer>`;
  }

  /* ---------- Language selectors ---------- */
  function bindLanguage() {
    document.addEventListener("change", e => { if (e.target.classList.contains("js-lang-select")) Lang.set(e.target.value); });
    document.addEventListener("click", e => { const b = e.target.closest("[data-set-lang]"); if (b) { Lang.set(b.dataset.setLang); toast(LANGUAGES[b.dataset.setLang].name + " selected", "success"); } });
    Lang.apply();
  }

  /* ---------- API connection status ---------- */
  let apiOnline = null;
  async function checkApi() {
    $$("[data-api-status]").forEach(el => { el.className = "api-status"; el.querySelector(".txt").textContent = "Checking server…"; });
    try { await Api.health(); apiOnline = true; } catch { apiOnline = false; }
    $$("[data-api-status]").forEach(el => {
      el.className = "api-status " + (apiOnline ? "online" : "offline");
      el.querySelector(".txt").textContent = apiOnline ? "Server connected" : "Server not reachable";
      el.title = API_BASE_URL;
    });
    document.dispatchEvent(new CustomEvent("apistatus", { detail: { online: apiOnline } }));
    return apiOnline;
  }

  /* Buttons that toggle password visibility */
  document.addEventListener("click", e => {
    const b = e.target.closest("[data-toggle-password]"); if (!b) return;
    const input = document.getElementById(b.dataset.togglePassword);
    const show = input.type === "password"; input.type = show ? "text" : "password";
    b.setAttribute("aria-label", show ? "Hide password" : "Show password");
    b.firstElementChild.className = show ? "fa-solid fa-eye-slash" : "fa-solid fa-eye";
  });

  document.addEventListener("DOMContentLoaded", () => {
    buildHeader(); buildFooter(); bindLanguage();
    if ($("[data-api-status]")) checkApi();
  });

  return { $, $$, esc, toast, openModal, closeModal, confirmDialog, store, fmtDate, fmtTime, page, checkApi, refreshAuthHeader: () => { const a = $("#authArea"); if (a) { a.innerHTML = authAreaHtml(); bindLogout(); Lang.apply(a); } }, get apiOnline() { return apiOnline; } };
})();
