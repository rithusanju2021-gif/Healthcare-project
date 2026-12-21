/* ==========================================================================
   auth.js — Phone+OTP, Phone+Password, and Email+Password auth forms.
   ========================================================================== */
(() => {
  const { $, $$, toast, openModal } = PHC;
  const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
  const PHONE_RE = /^(?:\+?[1-9]\d{7,14}|0?\d{10})$/;
  const OTP_RE = /^\d{6}$/;

  const setError = (input, msg) => {
    if (!input) return true;
    const slot = document.getElementById(input.id + "Error");
    if (slot) slot.textContent = msg || "";
    input.setAttribute("aria-invalid", msg ? "true" : "false");
    return !msg;
  };
  const rules = {
    name: v => v.trim().length >= 2 ? "" : "Enter your full name (at least 2 characters).",
    phone: v => PHONE_RE.test(v.replace(/[\s\-().]/g, "")) ? "" : "Enter a valid mobile number (e.g., 9876543210 or +919876543210).",
    email: v => EMAIL_RE.test(v.trim()) ? "" : "Enter a valid email address.",
    optionalEmail: v => !v.trim() || EMAIL_RE.test(v.trim()) ? "" : "Enter a valid email address.",
    otp: v => OTP_RE.test(v.trim()) ? "" : "Enter the 6-digit OTP.",
    loginPassword: v => v ? "" : "Enter your password.",
    optionalPassword: v => !v || (v.length >= 8 && /[A-Za-z]/.test(v) && /\d/.test(v)) ? "" : "Use at least 8 characters with a letter and a number."
  };
  function formError(form, msg) {
    const box = form.querySelector(".form-alert");
    if (!box) return;
    box.hidden = !msg;
    box.querySelector("span").textContent = msg || "";
  }
  function busy(btn, on, label) {
    btn.disabled = on;
    btn.innerHTML = on ? '<span class="spinner" style="width:18px;height:18px;border-width:2px"></span> Please wait…' : label;
  }
  function startCooldown(btn, seconds, defaultLabel) {
    let left = Math.max(1, parseInt(seconds, 10) || 60);
    btn.disabled = true;
    btn.textContent = `Resend in ${left}s`;
    const timer = setInterval(() => {
      left -= 1;
      if (left <= 0) {
        clearInterval(timer);
        btn.disabled = false;
        btn.textContent = defaultLabel;
      } else {
        btn.textContent = `Resend in ${left}s`;
      }
    }, 1000);
  }
  function nextUrl() {
    const n = new URLSearchParams(location.search).get("next");
    return n && /^[\w.-]+\.html([?#].*)?$/.test(n) ? n : "chatbot.html";
  }

  /* ---------- Login (Phone OTP | Phone Password | Email Password) ---------- */
  const login = $("#loginForm");
  if (login) {
    if (Api.isLoggedIn()) location.replace(nextUrl());

    const phoneGroup = $("#phoneFieldGroup"), otpGroup = $("#otpFieldGroup");
    const emailGroup = $("#emailFieldGroup"), pwGroup = $("#passwordFieldGroup");
    const phone = $("#phone"), otp = $("#loginOtp"), email = $("#email"), pw = $("#password");
    const btn = $("#loginBtn"), sendOtpBtn = $("#sendLoginOtpBtn"), infoBox = $("#loginInfo");
    let mode = "phone-otp";

    const MODE_LABELS = {
      "phone-otp": "Verify OTP & Login",
      "phone-pw": "Login with Mobile",
      "email": "Login with Email"
    };

    function applyMode(nextMode) {
      mode = nextMode;
      formError(login, "");
      if (infoBox) infoBox.hidden = true;
      $$("[data-login-mode]").forEach(t => {
        const active = t.dataset.loginMode === mode;
        t.setAttribute("aria-selected", active);
        t.className = "btn btn-sm " + (active ? "btn-primary" : "btn-secondary");
      });
      phoneGroup.hidden = mode === "email";
      otpGroup.hidden = mode !== "phone-otp";
      emailGroup.hidden = mode !== "email";
      pwGroup.hidden = mode === "phone-otp";
      btn.textContent = MODE_LABELS[mode];
    }

    $$("[data-login-mode]").forEach(tab => tab.addEventListener("click", () => applyMode(tab.dataset.loginMode)));

    sendOtpBtn && sendOtpBtn.addEventListener("click", async () => {
      formError(login, "");
      infoBox.hidden = true;
      if (!setError(phone, rules.phone(phone.value))) return;
      sendOtpBtn.disabled = true;
      try {
        const res = await Api.sendOtp({ phone_number: phone.value.trim(), purpose: "login" });
        infoBox.querySelector("span").textContent = res.message || "OTP sent if your number is registered.";
        infoBox.hidden = false;
        startCooldown(sendOtpBtn, res.resend_cooldown_seconds || 60, "Send OTP");
      } catch (err) {
        formError(login, err.message);
        sendOtpBtn.disabled = false;
      }
    });

    login.addEventListener("submit", async e => {
      e.preventDefault();
      formError(login, "");
      infoBox.hidden = true;
      let ok = false, payload = {};

      if (mode === "phone-otp") {
        ok = [setError(phone, rules.phone(phone.value)), setError(otp, rules.otp(otp.value))].every(Boolean);
        payload = { phone_number: phone.value.trim(), otp: otp.value.trim() };
      } else if (mode === "phone-pw") {
        ok = [setError(phone, rules.phone(phone.value)), setError(pw, rules.loginPassword(pw.value))].every(Boolean);
        payload = { phone_number: phone.value.trim(), password: pw.value };
      } else {
        ok = [setError(email, rules.email(email.value)), setError(pw, rules.loginPassword(pw.value))].every(Boolean);
        payload = { email: email.value.trim(), password: pw.value };
      }
      if (!ok) return;

      const label = MODE_LABELS[mode];
      busy(btn, true);
      try {
        const res = await Api.login(payload);
        if (!res.token) throw new Api.ApiError("The server did not return a session token.");
        Api.setSession(res.token, res.user, $("#remember").checked);
        if (res.user && res.user.language && LANGUAGES[res.user.language]) Lang.set(res.user.language);
        location.href = nextUrl();
      } catch (err) {
        formError(login, err.kind === "unauthorized" ? "Invalid credentials." : err.message);
        busy(btn, false, label);
      }
    });
  }

  /* ---------- Forgot password ---------- */
  const forgotModal = $("#forgotModal");
  if (forgotModal) {
    $("#forgotLink").addEventListener("click", e => { e.preventDefault(); $("#forgotMsg").hidden = true; openModal(forgotModal); });
    $("#forgotForm").addEventListener("submit", async e => {
      e.preventDefault();
      const em = $("#forgotEmail"), btn = $("#forgotBtn"), label = btn.innerHTML, msg = $("#forgotMsg");
      if (!setError(em, rules.email(em.value))) return;
      busy(btn, true);
      try {
        const res = await Api.forgotPassword({ email: em.value.trim() });
        msg.className = "alert alert-success";
        msg.querySelector("span").textContent = res.message || "If this email is registered, reset instructions have been sent.";
      } catch (err) {
        msg.className = "alert alert-error";
        msg.querySelector("span").textContent = err.message;
      }
      msg.hidden = false;
      busy(btn, false, label);
    });
  }

  /* ---------- Register (Mobile Number + OTP Verification) ---------- */
  const reg = $("#registerForm");
  const verifyForm = $("#verifyOtpForm");
  if (reg && verifyForm) {
    const name = $("#fullName"), phone = $("#phone"), email = $("#email");
    const pw = $("#password"), cpw = $("#confirmPassword"), lang = $("#preferredLanguage");
    const terms = $("#terms"), btn = $("#registerBtn"), label = btn.innerHTML;
    const regOtp = $("#regOtp"), verifyBtn = $("#verifyOtpBtn"), resendBtn = $("#resendRegOtpBtn");
    let pendingPhone = "";

    lang.innerHTML = Object.entries(LANGUAGES).map(([c, l]) => `<option value="${c}">${l.native} (${l.name})</option>`).join("");
    lang.value = Lang.current;

    const matchRule = v => (!pw.value && !v) || v === pw.value ? "" : "Passwords do not match.";

    reg.addEventListener("submit", async e => {
      e.preventDefault();
      formError(reg, "");
      const termsOk = terms.checked;
      $("#termsError").textContent = termsOk ? "" : "You must accept the terms to continue.";
      const ok = [
        setError(name, rules.name(name.value)),
        setError(phone, rules.phone(phone.value)),
        setError(email, rules.optionalEmail(email.value)),
        setError(pw, rules.optionalPassword(pw.value)),
        setError(cpw, matchRule(cpw.value)),
      ].every(Boolean) && termsOk;
      if (!ok) { (reg.querySelector('[aria-invalid="true"]') || terms).focus(); return; }

      busy(btn, true);
      try {
        const res = await Api.registerPhone({
          name: name.value.trim(),
          phone_number: phone.value.trim(),
          email: email.value.trim() || undefined,
          password: pw.value || undefined,
          language: lang.value,
        });
        pendingPhone = res.phone_number || phone.value.trim();
        $("#otpSentMsg").querySelector("span").textContent = res.message || "Verification OTP sent to your mobile number.";
        reg.hidden = true;
        verifyForm.hidden = false;
        regOtp.focus();
        startCooldown(resendBtn, res.resend_cooldown_seconds || 60, "Resend OTP");
      } catch (err) {
        formError(reg, err.message);
      } finally {
        busy(btn, false, label);
      }
    });

    verifyForm.addEventListener("submit", async e => {
      e.preventDefault();
      formError(verifyForm, "");
      if (!setError(regOtp, rules.otp(regOtp.value))) return;
      const vLabel = verifyBtn.innerHTML;
      busy(verifyBtn, true);
      try {
        const res = await Api.verifyOtp({
          phone_number: pendingPhone,
          otp: regOtp.value.trim(),
          purpose: "registration",
        });
        if (res.token) {
          Api.setSession(res.token, res.user, true);
          toast("Mobile verified! Welcome to Arogya AI.", "success");
          setTimeout(() => { location.href = "chatbot.html"; }, 600);
        } else {
          toast("Mobile verified. Please log in.", "success");
          setTimeout(() => { location.href = "login.html"; }, 700);
        }
      } catch (err) {
        formError(verifyForm, err.message);
        busy(verifyBtn, false, vLabel);
      }
    });

    resendBtn.addEventListener("click", async () => {
      formError(verifyForm, "");
      resendBtn.disabled = true;
      try {
        const res = await Api.sendOtp({ phone_number: pendingPhone, purpose: "registration" });
        $("#otpSentMsg").querySelector("span").textContent = res.message || "A new verification OTP has been sent.";
        startCooldown(resendBtn, res.resend_cooldown_seconds || 60, "Resend OTP");
      } catch (err) {
        formError(verifyForm, err.message);
        resendBtn.disabled = false;
      }
    });

    $("#backToRegBtn").addEventListener("click", () => {
      verifyForm.hidden = true;
      reg.hidden = false;
      formError(verifyForm, "");
    });
  }
})();
