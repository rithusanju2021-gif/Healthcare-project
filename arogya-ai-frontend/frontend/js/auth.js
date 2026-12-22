/* ==========================================================================
   auth.js — Login (Email/Phone + Password/OTP), Registration, OTP Verify,
   and Forgot/Reset Password handlers. Never fakes OTP verification.
   ========================================================================== */
(() => {
  const { $, $$, toast } = PHC;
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
    otp: v => OTP_RE.test(v.trim()) ? "" : "Enter the 6-digit verification code.",
    loginPassword: v => v ? "" : "Enter your password.",
    password: v => (v.length >= 8 && /[A-Za-z]/.test(v) && /\d/.test(v)) ? "" : "Use at least 8 characters with a letter and a number.",
  };

  function showBox(el, msg) {
    if (!el) return;
    el.querySelector("span").textContent = msg || "";
    el.hidden = !msg;
  }
  function busy(btn, on, label) {
    if (!btn) return;
    btn.disabled = on;
    btn.innerHTML = on
      ? '<span class="spinner" style="width:18px;height:18px;border-width:2px"></span> Please wait…'
      : label;
  }
  function startCooldown(btn, seconds, defaultLabel) {
    let left = Math.max(1, parseInt(seconds, 10) || 60);
    btn.disabled = true;
    btn.textContent = `Resend (${left}s)`;
    const timer = setInterval(() => {
      left -= 1;
      if (left <= 0) {
        clearInterval(timer);
        btn.disabled = false;
        btn.textContent = defaultLabel;
      } else {
        btn.textContent = `Resend (${left}s)`;
      }
    }, 1000);
  }
  function nextUrl() {
    const n = new URLSearchParams(location.search).get("next");
    return n && /^[\w.-]+\.html([?#].*)?$/.test(n) ? n : "dashboard.html";
  }

  /* ---------- 1. Login Page (Email+PW | Phone+PW | Phone OTP | Email OTP) ---------- */
  const login = $("#loginForm");
  if (login) {
    if (Api.isLoggedIn()) location.replace(nextUrl());

    const emailGroup = $("#emailFieldGroup"), phoneGroup = $("#phoneFieldGroup");
    const pwGroup = $("#passwordFieldGroup"), otpGroup = $("#otpFieldGroup");
    const email = $("#email"), phone = $("#phone"), pw = $("#password"), otp = $("#loginOtp");
    const btn = $("#loginBtn"), sendOtpBtn = $("#sendLoginOtpBtn");
    const errBox = login.querySelector(".form-alert"), infoBox = $("#loginInfo");
    let mode = "email-pw";

    const MODE_LABELS = {
      "email-pw": "Login with Email",
      "phone-pw": "Login with Mobile",
      "phone-otp": "Verify Phone OTP & Login",
      "email-otp": "Verify Email OTP & Login",
    };

    function applyMode(nextMode) {
      mode = nextMode;
      showBox(errBox, "");
      showBox(infoBox, "");
      $$("[data-login-mode]").forEach(t => {
        t.setAttribute("aria-selected", t.dataset.loginMode === mode);
      });
      const isEmail = mode.startsWith("email");
      const isOtp = mode.endsWith("otp");
      emailGroup.hidden = !isEmail;
      phoneGroup.hidden = isEmail;
      pwGroup.hidden = isOtp;
      otpGroup.hidden = !isOtp;
      btn.textContent = MODE_LABELS[mode];
    }

    $$("[data-login-mode]").forEach(t => t.addEventListener("click", () => applyMode(t.dataset.loginMode)));
    applyMode("email-pw");

    sendOtpBtn && sendOtpBtn.addEventListener("click", async () => {
      showBox(errBox, "");
      showBox(infoBox, "");
      const isEmail = mode === "email-otp";
      const valid = isEmail ? setError(email, rules.email(email.value)) : setError(phone, rules.phone(phone.value));
      if (!valid) return;

      sendOtpBtn.disabled = true;
      try {
        const payload = isEmail
          ? { channel: "email", email: email.value.trim(), purpose: "login" }
          : { channel: "phone", phone_number: phone.value.trim(), purpose: "login" };
        const res = await Api.sendOtp(payload);
        showBox(infoBox, res.message || "If registered and verified, a login OTP has been sent.");
        startCooldown(sendOtpBtn, res.resend_cooldown_seconds || 60, "Send OTP");
      } catch (err) {
        showBox(errBox, err.message);
        sendOtpBtn.disabled = false;
      }
    });

    login.addEventListener("submit", async e => {
      e.preventDefault();
      showBox(errBox, "");
      showBox(infoBox, "");

      let ok = false, payload = {};
      if (mode === "email-pw") {
        ok = [setError(email, rules.email(email.value)), setError(pw, rules.loginPassword(pw.value))].every(Boolean);
        payload = { email: email.value.trim(), password: pw.value };
      } else if (mode === "phone-pw") {
        ok = [setError(phone, rules.phone(phone.value)), setError(pw, rules.loginPassword(pw.value))].every(Boolean);
        payload = { phone_number: phone.value.trim(), password: pw.value };
      } else if (mode === "phone-otp") {
        ok = [setError(phone, rules.phone(phone.value)), setError(otp, rules.otp(otp.value))].every(Boolean);
        payload = { phone_number: phone.value.trim(), otp: otp.value.trim() };
      } else {
        ok = [setError(email, rules.email(email.value)), setError(otp, rules.otp(otp.value))].every(Boolean);
        payload = { email: email.value.trim(), otp: otp.value.trim() };
      }
      if (!ok) return;

      const label = MODE_LABELS[mode];
      busy(btn, true);
      try {
        const res = await Api.login(payload);
        if (!res.token) throw new Api.ApiError("Server did not return a session token.");
        Api.setSession(res.token, res.user, $("#remember").checked, res.refresh_token || null);
        if (res.user && res.user.language && LANGUAGES[res.user.language]) Lang.set(res.user.language);
        location.href = nextUrl();
      } catch (err) {
        showBox(errBox, err.kind === "unauthorized" ? "Invalid credentials. Please check and try again." : err.message);
        busy(btn, false, label);
      }
    });
  }

  /* ---------- 2. Registration Page ---------- */
  const reg = $("#registerForm");
  if (reg) {
    const name = $("#fullName"), email = $("#email"), phone = $("#phone");
    const pw = $("#password"), cpw = $("#confirmPassword"), lang = $("#preferredLanguage");
    const verifyChannel = $("#verifyChannel"), terms = $("#terms");
    const btn = $("#registerBtn"), label = btn.innerHTML, errBox = reg.querySelector(".form-alert");

    lang.innerHTML = Object.entries(LANGUAGES).map(([c, l]) => `<option value="${c}">${l.native} (${l.name})</option>`).join("");
    lang.value = Lang.current;
    const matchRule = v => v === pw.value ? "" : "Passwords do not match.";

    reg.addEventListener("submit", async e => {
      e.preventDefault();
      showBox(errBox, "");
      const termsOk = terms.checked;
      $("#termsError").textContent = termsOk ? "" : "You must accept the policy and disclaimer to continue.";
      const ok = [
        setError(name, rules.name(name.value)),
        setError(email, rules.email(email.value)),
        setError(phone, rules.phone(phone.value)),
        setError(pw, rules.password(pw.value)),
        setError(cpw, matchRule(cpw.value)),
      ].every(Boolean) && termsOk;
      if (!ok) { (reg.querySelector('[aria-invalid="true"]') || terms).focus(); return; }

      busy(btn, true);
      try {
        const res = await Api.registerAuth({
          name: name.value.trim(),
          email: email.value.trim(),
          phone_number: phone.value.trim(),
          password: pw.value,
          language: lang.value,
          verify_channel: verifyChannel.value,
        });
        toast("OTP sent! Complete verification to activate your account.", "success");
        const chan = res.verification_channel || verifyChannel.value;
        const qp = new URLSearchParams({
          channel: chan,
          purpose: "registration",
          phone: res.phone_number || phone.value.trim(),
          email: res.email || email.value.trim(),
          cooldown: String(res.resend_cooldown_seconds || 60),
        });
        location.href = "verify.html?" + qp.toString();
      } catch (err) {
        showBox(errBox, err.message);
        busy(btn, false, label);
      }
    });
  }

  /* ---------- 3. Dedicated Email / Phone Verification Page ---------- */
  const verifyForm = $("#verifyPageForm");
  if (verifyForm) {
    const params = new URLSearchParams(location.search);
    const vPhoneGroup = $("#vPhoneGroup"), vEmailGroup = $("#vEmailGroup");
    const vPhone = $("#vPhone"), vEmail = $("#vEmail"), vPurpose = $("#vPurpose"), vCode = $("#vCode");
    const sendBtn = $("#vSendBtn"), submitBtn = $("#vSubmitBtn");
    const errBox = $("#verifyError"), infoBox = $("#verifyInfo");
    let channel = params.get("channel") === "email" ? "email" : "phone";

    if (params.get("phone")) vPhone.value = params.get("phone");
    if (params.get("email")) vEmail.value = params.get("email");
    if (params.get("purpose") && [...vPurpose.options].some(o => o.value === params.get("purpose"))) {
      vPurpose.value = params.get("purpose");
    }
    if (params.get("cooldown")) {
      showBox(infoBox, "A verification OTP was just sent. Enter the 6-digit code below.");
      startCooldown(sendBtn, parseInt(params.get("cooldown"), 10), "Send / Resend OTP");
    }

    function applyChannel(ch) {
      channel = ch;
      $$("[data-verify-channel]").forEach(t => t.setAttribute("aria-selected", t.dataset.verifyChannel === ch));
      vPhoneGroup.hidden = ch !== "phone";
      vEmailGroup.hidden = ch !== "email";
    }
    $$("[data-verify-channel]").forEach(t => t.addEventListener("click", () => applyChannel(t.dataset.verifyChannel)));
    applyChannel(channel);

    sendBtn.addEventListener("click", async () => {
      showBox(errBox, "");
      showBox(infoBox, "");
      const ok = channel === "email" ? setError(vEmail, rules.email(vEmail.value)) : setError(vPhone, rules.phone(vPhone.value));
      if (!ok) return;
      sendBtn.disabled = true;
      try {
        const payload = channel === "email"
          ? { channel: "email", email: vEmail.value.trim(), purpose: vPurpose.value }
          : { channel: "phone", phone_number: vPhone.value.trim(), purpose: vPurpose.value };
        const res = await Api.sendOtp(payload);
        showBox(infoBox, res.message || "Verification code sent.");
        startCooldown(sendBtn, res.resend_cooldown_seconds || 60, "Send / Resend OTP");
      } catch (err) {
        showBox(errBox, err.message);
        sendBtn.disabled = false;
      }
    });

    verifyForm.addEventListener("submit", async e => {
      e.preventDefault();
      showBox(errBox, "");
      showBox(infoBox, "");
      const targetOk = channel === "email" ? setError(vEmail, rules.email(vEmail.value)) : setError(vPhone, rules.phone(vPhone.value));
      const codeOk = setError(vCode, rules.otp(vCode.value));
      if (!targetOk || !codeOk) return;

      const label = submitBtn.innerHTML;
      busy(submitBtn, true);
      try {
        const payload = {
          channel,
          purpose: vPurpose.value,
          otp: vCode.value.trim(),
          ...(channel === "email" ? { email: vEmail.value.trim() } : { phone_number: vPhone.value.trim() }),
        };
        const res = await Api.verifyOtp(payload);
        if (res.token) Api.setSession(res.token, res.user, true, res.refresh_token || null);
        toast(res.message || "Verified successfully!", "success");
        setTimeout(() => { location.href = "dashboard.html"; }, 600);
      } catch (err) {
        showBox(errBox, err.message);
        busy(submitBtn, false, label);
      }
    });
  }

  /* ---------- 4. Dedicated Forgot / Reset Password Page ---------- */
  const fpReq = $("#fpRequestForm"), fpReset = $("#fpResetForm");
  if (fpReq && fpReset) {
    const errBox = $("#recError"), okBox = $("#recSuccess");
    const params = new URLSearchParams(location.search);

    function applyTab(tab) {
      showBox(errBox, "");
      showBox(okBox, "");
      $$("[data-recovery-tab]").forEach(t => t.setAttribute("aria-selected", t.dataset.recoveryTab === tab));
      fpReq.hidden = tab !== "request";
      fpReset.hidden = tab !== "reset";
    }
    $$("[data-recovery-tab]").forEach(t => t.addEventListener("click", () => applyTab(t.dataset.recoveryTab)));

    if (params.get("reset_token")) {
      $("#rpToken").value = params.get("reset_token");
      applyTab("reset");
    }

    fpReq.addEventListener("submit", async e => {
      e.preventDefault();
      showBox(errBox, "");
      showBox(okBox, "");
      const em = $("#fpEmail");
      if (!setError(em, rules.email(em.value))) return;
      const btn = $("#fpSendBtn"), label = btn.innerHTML;
      busy(btn, true);
      try {
        const res = await Api.forgotPassword({ email: em.value.trim() });
        showBox(okBox, res.message || "If registered, reset instructions were sent.");
      } catch (err) {
        showBox(errBox, err.message);
      } finally { busy(btn, false, label); }
    });

    fpReset.addEventListener("submit", async e => {
      e.preventDefault();
      showBox(errBox, "");
      showBox(okBox, "");
      const tok = $("#rpToken"), npw = $("#rpPassword"), cpw = $("#rpConfirm");
      const ok = [
        setError(tok, tok.value.trim() ? "" : "Enter your reset token."),
        setError(npw, rules.password(npw.value)),
        setError(cpw, cpw.value === npw.value ? "" : "Passwords do not match."),
      ].every(Boolean);
      if (!ok) return;
      const btn = $("#rpSubmitBtn"), label = btn.innerHTML;
      busy(btn, true);
      try {
        const res = await Api.resetPassword({ token: tok.value.trim(), password: npw.value });
        showBox(okBox, res.message || "Password reset complete. Redirecting to login…");
        toast("Password updated!", "success");
        setTimeout(() => { location.href = "login.html"; }, 1100);
      } catch (err) {
        showBox(errBox, err.message);
        busy(btn, false, label);
      }
    });
  }
})();
