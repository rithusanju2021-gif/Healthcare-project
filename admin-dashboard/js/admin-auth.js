/* ==========================================================================
   admin-auth.js — dedicated administrator login handler.
   ========================================================================== */
(() => {
  const form = document.getElementById("adminLoginForm");
  const emailEl = document.getElementById("adminEmail");
  const pwEl = document.getElementById("adminPassword");
  const btn = document.getElementById("adminLoginBtn");
  const alertBox = document.getElementById("loginAlert");
  const statusPill = document.getElementById("serverStatus");
  const togglePw = document.getElementById("togglePw");

  if (AdminApi.isAuthenticated()) {
    AdminApi.me()
      .then(() => { location.replace("index.html"); })
      .catch(() => { AdminApi.clearSession(); });
  }

  function showError(msg) {
    alertBox.querySelector("span").textContent = msg;
    alertBox.hidden = !msg;
  }

  togglePw.addEventListener("click", () => {
    const show = pwEl.type === "password";
    pwEl.type = show ? "text" : "password";
    togglePw.setAttribute("aria-label", show ? "Hide password" : "Show password");
    togglePw.firstElementChild.className = show ? "fa-solid fa-eye-slash" : "fa-solid fa-eye";
  });

  AdminApi.health()
    .then(() => {
      statusPill.className = "status-pill online";
      statusPill.innerHTML = '<span class="dot"></span> API Connected';
    })
    .catch(() => {
      statusPill.className = "status-pill offline";
      statusPill.innerHTML = '<span class="dot"></span> API Unreachable';
    });

  form.addEventListener("submit", async e => {
    e.preventDefault();
    showError("");
    const email = emailEl.value.trim();
    const password = pwEl.value;
    if (!email || !password) {
      showError("Enter both administrator email and password.");
      return;
    }

    btn.disabled = true;
    const orig = btn.innerHTML;
    btn.textContent = "Verifying…";

    try {
      const res = await AdminApi.login({ email, password });
      AdminApi.setSession(res.token, res.admin, res.refresh_token || null);
      location.replace("index.html");
    } catch (err) {
      showError(err.message || "Invalid administrator credentials.");
      btn.disabled = false;
      btn.innerHTML = orig;
    }
  });
})();
