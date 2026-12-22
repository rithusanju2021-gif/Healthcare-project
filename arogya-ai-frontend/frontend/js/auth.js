/* ==========================================================================
   auth.js — Supabase Auth (Email OTP + Phone SMS OTP) with seamless fallback
   to the Flask backend OTP/password endpoints. Never fakes OTP verification.
   ========================================================================== */
(() => {
  const { $, $$, toast } = PHC;
  const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
  const OTP_RE = /^\d{6}$/;

  /* Format user phone input + country code into E.164 (India +91 default) */
  function toE164(raw, countryCode = "+91") {
    const cleaned = String(raw || "").replace(/[\s\-().]/g, "");
    if (!cleaned) return { ok: false, error: "Enter your mobile number." };
    let candidate = cleaned;
    if (candidate.startsWith("00")) candidate = "+" + candidate.slice(2);
    if (!candidate.startsWith("+")) {
      let digits = candidate.replace(/^0+/, "");
      if (countryCode === "+91" && digits.length === 12 && digits.startsWith("91")) {
        candidate = "+" + digits;
      } else if (countryCode === "+91" && digits.length === 10) {
        if (!/^[6-9]/.test(digits)) {
          return { ok: false, error: "Indian mobile numbers must start with 6, 7, 8, or 9." };
        }
        candidate = "+91" + digits;
      } else if (/^\d{7,14}$/.test(digits)) {
        candidate = countryCode + digits;
      } else {
        return { ok: false, error: "Enter a valid mobile number (e.g., 9876543210 or +919876543210)." };
      }
    }
    if (!/^\+[1-9]\d{7,14}$/.test(candidate)) {
      return { ok: false, error: "Enter a valid international E.164 phone number." };
    }
    return { ok: true, value: candidate };
  }

  function maskDest(channel, dest) {
    if (!dest) return "";
    if (channel === "email" && dest.includes("@")) {
      const [l, d] = dest.split("@");
      return (l.length <= 2 ? l[0] + "*" : l[0] + "***" + l.slice(-1)) + "@" + d;
    }
    if (dest.length > 6) return dest.slice(0, 3) + "*****" + dest.slice(-4);
    return "****";
  }

  function formatMMSS(totalSeconds) {
    const s = Math.max(0, Math.floor(totalSeconds));
    const m = Math.floor(s / 60);
    const r = s % 60;
    return `${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
  }

  const setError = (input, msg) => {
    if (!input) return true;
    const slot = document.getElementById(input.id + "Error");
    if (slot) slot.textContent = msg || "";
    input.setAttribute("aria-invalid", msg ? "true" : "false");
    return !msg;
  };
  const rules = {
    name: v => v.trim().length >= 2 ? "" : "Enter your full name (at least 2 characters).",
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

  /* Reusable cooldown & expiry countdown manager */
  function createCountdownPair({ resendBtn, resendLabel, expiryPill, expiryText, verifyBtn }) {
    let cdTimer = null;
    let exTimer = null;
    let expired = false;

    function stop() {
      if (cdTimer) { clearInterval(cdTimer); cdTimer = null; }
      if (exTimer) { clearInterval(exTimer); exTimer = null; }
    }

    function start(cooldownSec = 60, expirySec = 300) {
      stop();
      expired = false;
      if (verifyBtn) verifyBtn.disabled = false;

      if (resendBtn) {
        let left = Math.max(1, parseInt(cooldownSec, 10) || 60);
        resendBtn.disabled = true;
        resendBtn.textContent = `Resend OTP (${left}s)`;
        cdTimer = setInterval(() => {
          left -= 1;
          if (left <= 0) {
            clearInterval(cdTimer);
            cdTimer = null;
            resendBtn.disabled = false;
            resendBtn.textContent = resendLabel || "Resend OTP";
          } else {
            resendBtn.textContent = `Resend OTP (${left}s)`;
          }
        }, 1000);
      }

      if (expiryText) {
        let left = Math.max(10, parseInt(expirySec, 10) || 300);
        expiryPill && expiryPill.classList.remove("expired");
        expiryText.textContent = `Expires in ${formatMMSS(left)}`;
        exTimer = setInterval(() => {
          left -= 1;
          if (left <= 0) {
            clearInterval(exTimer);
            exTimer = null;
            expired = true;
            expiryPill && expiryPill.classList.add("expired");
            expiryText.textContent = "OTP expired — resend a new code";
            if (verifyBtn) verifyBtn.disabled = true;
          } else {
            expiryText.textContent = `Expires in ${formatMMSS(left)}`;
          }
        }, 1000);
      }
    }

    return { start, stop, isExpired: () => expired };
  }

  function nextUrl() {
    const n = new URLSearchParams(location.search).get("next");
    return n && /^[\w.-]+\.html([?#].*)?$/.test(n) ? n : "dashboard.html";
  }

  async function initProviderBadge(badgeEl) {
    if (typeof SupabaseAuth === "undefined") return false;
    await SupabaseAuth.init();
    const enabled = SupabaseAuth.isEnabled();
    if (badgeEl) {
      badgeEl.querySelector("span").textContent = enabled
        ? "Secured by Supabase Auth (Email & SMS OTP)"
        : "Backend Auth Mode (configure Supabase keys for Supabase OTP)";
      badgeEl.hidden = false;
    }
    return enabled;
  }

  /* ---------- 1. Login Page (Email OTP | Phone SMS OTP + Optional Password) ---------- */
  const loginForm = $("#loginForm");
  const loginOtpForm = $("#loginOtpForm");
  if (loginForm && loginOtpForm) {
    if (Api.isLoggedIn()) location.replace(nextUrl());

    const emailGroup = $("#emailFieldGroup"), phoneGroup = $("#phoneFieldGroup");
    const pwGroup = $("#passwordFieldGroup"), forgotRow = $("#forgotPwRow");
    const email = $("#email"), phone = $("#phone"), ccSel = $("#countryCode"), pw = $("#password");
    const loginBtn = $("#loginBtn"), togglePwModeBtn = $("#togglePwModeBtn");
    const errBox = $("#loginError"), infoBox = $("#loginInfo");
    const otpInput = $("#loginOtp"), verifyBtn = $("#verifyLoginOtpBtn");
    const resendBtn = $("#resendLoginOtpBtn"), backBtn = $("#backToLoginBtn");
    const destDisplay = $("#otpDestDisplay"), rememberEl = $("#remember");

    let channel = "email";
    let usePassword = false;
    let pendingTarget = "";
    let usingSupabase = false;

    const timers = createCountdownPair({
      resendBtn,
      resendLabel: "Resend OTP",
      expiryPill: $("#loginExpiryPill"),
      expiryText: $("#loginExpiryText"),
      verifyBtn,
    });

    initProviderBadge($("#authProviderBadge")).then(en => {
      usingSupabase = en;
      updateSubmitLabel();
    });

    function updateSubmitLabel() {
      if (usePassword) {
        loginBtn.textContent = channel === "email" ? "Sign In with Email" : "Sign In with Phone";
        togglePwModeBtn.textContent = "Use OTP instead";
      } else {
        loginBtn.textContent = channel === "email" ? "Send Email OTP" : "Send SMS OTP";
        togglePwModeBtn.textContent = "Use password instead";
      }
      pwGroup.hidden = !usePassword;
      forgotRow.hidden = !(usePassword && channel === "email");
    }

    function applyChannel(next) {
      channel = next;
      showBox(errBox, "");
      showBox(infoBox, "");
      $$("[data-channel-tab]").forEach(b => b.setAttribute("aria-selected", b.dataset.channelTab === channel));
      emailGroup.hidden = channel !== "email";
      phoneGroup.hidden = channel !== "phone";
      updateSubmitLabel();
    }

    $$("[data-channel-tab]").forEach(b => b.addEventListener("click", () => {
      if (!loginOtpForm.hidden) {
        timers.stop();
        loginOtpForm.hidden = true;
        loginForm.hidden = false;
      }
      applyChannel(b.dataset.channelTab);
    }));

    togglePwModeBtn.addEventListener("click", () => {
      usePassword = !usePassword;
      showBox(errBox, "");
      updateSubmitLabel();
    });

    async function sendLoginOtp(target) {
      if (usingSupabase) {
        if (channel === "email") {
          await SupabaseAuth.sendEmailOtp(target, { shouldCreateUser: false });
        } else {
          await SupabaseAuth.sendPhoneOtp(target, { shouldCreateUser: false });
        }
        const cfg = SupabaseAuth.getConfig();
        return { cooldown: cfg.otp_resend_cooldown_seconds || 60, expiry: cfg.otp_expiry_seconds || 300 };
      }
      const payload = channel === "email"
        ? { channel: "email", email: target, purpose: "login" }
        : { channel: "phone", phone_number: target, purpose: "login" };
      const res = await Api.sendOtp(payload);
      return { cooldown: res.resend_cooldown_seconds || 60, expiry: res.expires_in_seconds || 300 };
    }

    loginForm.addEventListener("submit", async e => {
      e.preventDefault();
      showBox(errBox, "");
      showBox(infoBox, "");

      let target = "";
      if (channel === "email") {
        if (!setError(email, rules.email(email.value))) return;
        target = email.value.trim().toLowerCase();
      } else {
        const resPh = toE164(phone.value, ccSel.value);
        if (!setError(phone, resPh.ok ? "" : resPh.error)) return;
        target = resPh.value;
      }

      const origLabel = loginBtn.textContent;
      if (usePassword) {
        if (!setError(pw, rules.loginPassword(pw.value))) return;
        busy(loginBtn, true);
        try {
          if (usingSupabase) {
            const creds = channel === "email"
              ? { email: target, password: pw.value }
              : { phone: target, password: pw.value };
            const data = await SupabaseAuth.signInWithPassword(creds);
            const user = await SupabaseAuth.syncAndStoreSession(data.session, rememberEl.checked);
            if (user.language && LANGUAGES[user.language]) Lang.set(user.language);
            location.href = nextUrl();
            return;
          }
          const payload = channel === "email"
            ? { email: target, password: pw.value }
            : { phone_number: target, password: pw.value };
          const res = await Api.login(payload);
          if (!res.token) throw new Api.ApiError("Server did not return a session token.");
          Api.setSession(res.token, res.user, rememberEl.checked, res.refresh_token || null);
          if (typeof SupabaseAuth !== "undefined") SupabaseAuth.markProvider("local", rememberEl.checked);
          if (res.user && res.user.language && LANGUAGES[res.user.language]) Lang.set(res.user.language);
          location.href = nextUrl();
        } catch (err) {
          showBox(errBox, err.message || "Invalid credentials. Please try again.");
          busy(loginBtn, false, origLabel);
        }
        return;
      }

      // OTP Login Step 1: send real OTP
      busy(loginBtn, true);
      try {
        const timing = await sendLoginOtp(target);
        pendingTarget = target;
        destDisplay.textContent = maskDest(channel, target);
        loginForm.hidden = true;
        loginOtpForm.hidden = false;
        otpInput.value = "";
        otpInput.focus();
        showBox(infoBox, `Verification code sent to ${maskDest(channel, target)}.`);
        timers.start(timing.cooldown, timing.expiry);
        toast("OTP sent successfully!", "success");
      } catch (err) {
        const msg = String(err.message || "");
        if (/signups not allowed|user not found/i.test(msg)) {
          showBox(errBox, "No account found for this contact. Please register first.");
        } else {
          showBox(errBox, msg || "Unable to send verification code right now.");
        }
      } finally {
        busy(loginBtn, false, origLabel);
      }
    });

    resendBtn.addEventListener("click", async () => {
      if (!pendingTarget) return;
      showBox(errBox, "");
      showBox(infoBox, "");
      resendBtn.disabled = true;
      try {
        const timing = await sendLoginOtp(pendingTarget);
        showBox(infoBox, `A new code has been sent to ${maskDest(channel, pendingTarget)}.`);
        timers.start(timing.cooldown, timing.expiry);
        toast("New OTP sent.", "success");
      } catch (err) {
        showBox(errBox, err.message || "Could not resend OTP.");
        resendBtn.disabled = false;
      }
    });

    backBtn.addEventListener("click", () => {
      timers.stop();
      loginOtpForm.hidden = true;
      loginForm.hidden = false;
      showBox(errBox, "");
      showBox(infoBox, "");
    });

    loginOtpForm.addEventListener("submit", async e => {
      e.preventDefault();
      showBox(errBox, "");
      showBox(infoBox, "");
      if (timers.isExpired()) {
        showBox(errBox, "This OTP has expired. Click 'Resend OTP' for a new code.");
        return;
      }
      if (!setError(otpInput, rules.otp(otpInput.value))) return;
      const code = otpInput.value.trim();
      const origLabel = verifyBtn.textContent;
      busy(verifyBtn, true);
      try {
        if (usingSupabase) {
          const data = channel === "email"
            ? await SupabaseAuth.verifyEmailOtp(pendingTarget, code)
            : await SupabaseAuth.verifyPhoneOtp(pendingTarget, code);
          const user = await SupabaseAuth.syncAndStoreSession(data.session, rememberEl.checked);
          timers.stop();
          if (user.language && LANGUAGES[user.language]) Lang.set(user.language);
          toast("Signed in successfully!", "success");
          location.href = nextUrl();
          return;
        }
        const payload = channel === "email"
          ? { email: pendingTarget, otp: code }
          : { phone_number: pendingTarget, otp: code };
        const res = await Api.login(payload);
        if (!res.token) throw new Api.ApiError("Server did not return a session token.");
        timers.stop();
        Api.setSession(res.token, res.user, rememberEl.checked, res.refresh_token || null);
        if (typeof SupabaseAuth !== "undefined") SupabaseAuth.markProvider("local", rememberEl.checked);
        if (res.user && res.user.language && LANGUAGES[res.user.language]) Lang.set(res.user.language);
        toast("Signed in successfully!", "success");
        location.href = nextUrl();
      } catch (err) {
        showBox(errBox, err.message || "Invalid or expired OTP code.");
        busy(verifyBtn, false, origLabel);
      }
    });

    applyChannel("email");
  }

  /* ---------- 2. Registration Page (OTP-first + Optional Password) ---------- */
  const regForm = $("#registerForm");
  const regOtpForm = $("#regOtpForm");
  if (regForm && regOtpForm) {
    const nameEl = $("#fullName"), emailEl = $("#email"), phoneEl = $("#phone"), ccSel = $("#regCountryCode");
    const langSel = $("#preferredLanguage"), verifySel = $("#verifyChannel");
    const usePwChk = $("#usePasswordReg"), pwGroup = $("#regPasswordGroup");
    const pwEl = $("#password"), cpwEl = $("#confirmPassword"), termsEl = $("#terms");
    const regBtn = $("#registerBtn"), errBox = $("#regError"), infoBox = $("#regInfo");
    const otpCodeEl = $("#regOtpCode"), verifyOtpBtn = $("#verifyRegOtpBtn");
    const resendBtn = $("#resendRegOtpBtn"), backBtn = $("#backToRegBtn"), destDisplay = $("#regOtpDestDisplay");

    let usingSupabase = false;
    let pendingState = null;

    langSel.innerHTML = Object.entries(LANGUAGES).map(([c, l]) => `<option value="${c}">${l.native} (${l.name})</option>`).join("");
    langSel.value = Lang.current;

    initProviderBadge($("#regProviderBadge")).then(en => { usingSupabase = en; });

    usePwChk.addEventListener("change", () => {
      pwGroup.hidden = !usePwChk.checked;
    });

    const timers = createCountdownPair({
      resendBtn,
      resendLabel: "Resend OTP",
      expiryPill: $("#regExpiryPill"),
      expiryText: $("#regExpiryText"),
      verifyBtn: verifyOtpBtn,
    });

    regForm.addEventListener("submit", async e => {
      e.preventDefault();
      showBox(errBox, "");
      showBox(infoBox, "");

      const termsOk = termsEl.checked;
      $("#termsError").textContent = termsOk ? "" : "You must accept the policy and disclaimer to continue.";
      const phRes = toE164(phoneEl.value, ccSel.value);
      const checks = [
        setError(nameEl, rules.name(nameEl.value)),
        setError(emailEl, rules.email(emailEl.value)),
        setError(phoneEl, phRes.ok ? "" : phRes.error),
      ];
      if (usePwChk.checked) {
        checks.push(
          setError(pwEl, rules.password(pwEl.value)),
          setError(cpwEl, cpwEl.value === pwEl.value ? "" : "Passwords do not match.")
        );
      }
      if (!checks.every(Boolean) || !termsOk) {
        (regForm.querySelector('[aria-invalid="true"]') || termsEl).focus();
        return;
      }

      const fullName = nameEl.value.trim();
      const email = emailEl.value.trim().toLowerCase();
      const phoneE164 = phRes.value;
      const lang = langSel.value;
      const channel = verifySel.value;
      const password = usePwChk.checked ? pwEl.value : "";
      const origLabel = regBtn.innerHTML;

      busy(regBtn, true);
      try {
        if (usingSupabase) {
          const metadata = { full_name: fullName, preferred_language: lang, phone_number: phoneE164 };
          if (password) {
            const signUpRes = await SupabaseAuth.signUpWithPassword(
              channel === "email"
                ? { email, password, metadata }
                : { phone: phoneE164, password, metadata }
            );
            if (signUpRes && signUpRes.session) {
              await SupabaseAuth.syncAndStoreSession(signUpRes.session, true, { full_name: fullName, preferred_language: lang });
              toast("Account created!", "success");
              location.href = "dashboard.html";
              return;
            }
          } else if (channel === "email") {
            await SupabaseAuth.sendEmailOtp(email, { shouldCreateUser: true, metadata });
          } else {
            await SupabaseAuth.sendPhoneOtp(phoneE164, { shouldCreateUser: true, metadata });
          }

          const cfg = SupabaseAuth.getConfig();
          pendingState = { channel, target: channel === "email" ? email : phoneE164, fullName, lang, email, phoneE164 };
          destDisplay.textContent = maskDest(channel, pendingState.target);
          regForm.hidden = true;
          regOtpForm.hidden = false;
          otpCodeEl.value = "";
          otpCodeEl.focus();
          showBox(infoBox, `Verification OTP sent to ${maskDest(channel, pendingState.target)}.`);
          timers.start(cfg.otp_resend_cooldown_seconds || 60, cfg.otp_expiry_seconds || 300);
          toast("OTP sent! Verify to finish creating your account.", "success");
          return;
        }

        // Backend fallback registration
        const res = await Api.registerAuth({
          name: fullName,
          email,
          phone_number: phoneE164,
          password: password || undefined,
          language: lang,
          verify_channel: channel,
        });
        toast("OTP sent! Complete verification to activate your account.", "success");
        const sentChan = res.verification_channel || channel;
        const qp = new URLSearchParams({
          channel: sentChan,
          purpose: "registration",
          phone: res.phone_number || phoneE164,
          email: res.email || email,
          cooldown: String(res.resend_cooldown_seconds || 60),
          expiry: String(res.expires_in_seconds || 300),
        });
        location.href = "verify.html?" + qp.toString();
      } catch (err) {
        const msg = String(err.message || "");
        if (/already registered|already exists/i.test(msg)) {
          showBox(errBox, "An account with this email or phone already exists. Please log in instead.");
        } else {
          showBox(errBox, msg || "Registration failed. Please try again.");
        }
      } finally {
        busy(regBtn, false, origLabel);
      }
    });

    resendBtn.addEventListener("click", async () => {
      if (!pendingState) return;
      showBox(errBox, "");
      showBox(infoBox, "");
      resendBtn.disabled = true;
      try {
        const metadata = { full_name: pendingState.fullName, preferred_language: pendingState.lang, phone_number: pendingState.phoneE164 };
        if (pendingState.channel === "email") {
          await SupabaseAuth.sendEmailOtp(pendingState.target, { shouldCreateUser: true, metadata });
        } else {
          await SupabaseAuth.sendPhoneOtp(pendingState.target, { shouldCreateUser: true, metadata });
        }
        const cfg = SupabaseAuth.getConfig();
        showBox(infoBox, `A fresh OTP was sent to ${maskDest(pendingState.channel, pendingState.target)}.`);
        timers.start(cfg.otp_resend_cooldown_seconds || 60, cfg.otp_expiry_seconds || 300);
      } catch (err) {
        showBox(errBox, err.message || "Could not resend OTP.");
        resendBtn.disabled = false;
      }
    });

    backBtn.addEventListener("click", () => {
      timers.stop();
      regOtpForm.hidden = true;
      regForm.hidden = false;
      showBox(errBox, "");
      showBox(infoBox, "");
    });

    regOtpForm.addEventListener("submit", async e => {
      e.preventDefault();
      if (!pendingState) return;
      showBox(errBox, "");
      showBox(infoBox, "");
      if (timers.isExpired()) {
        showBox(errBox, "This OTP expired. Click 'Resend OTP' for a new code.");
        return;
      }
      if (!setError(otpCodeEl, rules.otp(otpCodeEl.value))) return;
      const code = otpCodeEl.value.trim();
      const origLabel = verifyOtpBtn.textContent;
      busy(verifyOtpBtn, true);
      try {
        const data = pendingState.channel === "email"
          ? await SupabaseAuth.verifyEmailOtp(pendingState.target, code)
          : await SupabaseAuth.verifyPhoneOtp(pendingState.target, code);
        const user = await SupabaseAuth.syncAndStoreSession(data.session, true, {
          full_name: pendingState.fullName,
          preferred_language: pendingState.lang,
        });
        timers.stop();
        if (user.language && LANGUAGES[user.language]) Lang.set(user.language);
        toast("Account verified! Redirecting to dashboard…", "success");
        location.href = "dashboard.html";
      } catch (err) {
        showBox(errBox, err.message || "Invalid or expired OTP code.");
        busy(verifyOtpBtn, false, origLabel);
      }
    });
  }

  /* ---------- 3. Dedicated Email / Phone Verification Page ---------- */
  const verifyForm = $("#verifyPageForm");
  if (verifyForm) {
    const params = new URLSearchParams(location.search);
    const vPhoneGroup = $("#vPhoneGroup"), vEmailGroup = $("#vEmailGroup"), vPurposeGroup = $("#vPurposeGroup");
    const vPhone = $("#vPhone"), vCC = $("#vCountryCode"), vEmail = $("#vEmail"), vPurpose = $("#vPurpose"), vCode = $("#vCode");
    const sendBtn = $("#vSendBtn"), submitBtn = $("#vSubmitBtn");
    const errBox = $("#verifyError"), infoBox = $("#verifyInfo");
    let channel = params.get("channel") === "phone" ? "phone" : "email";
    let usingSupabase = false;

    const timers = createCountdownPair({
      resendBtn: sendBtn,
      resendLabel: "Send / Resend OTP",
      expiryPill: $("#vExpiryPill"),
      expiryText: $("#vExpiryText"),
      verifyBtn: submitBtn,
    });

    if (typeof SupabaseAuth !== "undefined") {
      SupabaseAuth.init().then(cfg => {
        usingSupabase = SupabaseAuth.isEnabled();
        if (usingSupabase && vPurposeGroup) vPurposeGroup.hidden = true;
        if (params.get("cooldown")) {
          showBox(infoBox, "A verification OTP was just sent. Enter the 6-digit code below.");
          timers.start(parseInt(params.get("cooldown"), 10) || cfg.otp_resend_cooldown_seconds, parseInt(params.get("expiry"), 10) || cfg.otp_expiry_seconds);
        }
      });
    }

    if (params.get("phone")) vPhone.value = params.get("phone");
    if (params.get("email")) vEmail.value = params.get("email");
    if (params.get("purpose") && [...vPurpose.options].some(o => o.value === params.get("purpose"))) {
      vPurpose.value = params.get("purpose");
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
      let target = "";
      if (channel === "email") {
        if (!setError(vEmail, rules.email(vEmail.value))) return;
        target = vEmail.value.trim().toLowerCase();
      } else {
        const ph = toE164(vPhone.value, vCC ? vCC.value : "+91");
        if (!setError(vPhone, ph.ok ? "" : ph.error)) return;
        target = ph.value;
      }

      sendBtn.disabled = true;
      try {
        if (usingSupabase) {
          if (channel === "email") await SupabaseAuth.sendEmailOtp(target, { shouldCreateUser: false });
          else await SupabaseAuth.sendPhoneOtp(target, { shouldCreateUser: false });
          const cfg = SupabaseAuth.getConfig();
          showBox(infoBox, `Verification OTP sent to ${maskDest(channel, target)}.`);
          timers.start(cfg.otp_resend_cooldown_seconds || 60, cfg.otp_expiry_seconds || 300);
          return;
        }
        const payload = channel === "email"
          ? { channel: "email", email: target, purpose: vPurpose.value }
          : { channel: "phone", phone_number: target, purpose: vPurpose.value };
        const res = await Api.sendOtp(payload);
        showBox(infoBox, res.message || "Verification code sent.");
        timers.start(res.resend_cooldown_seconds || 60, res.expires_in_seconds || 300);
      } catch (err) {
        showBox(errBox, err.message);
        sendBtn.disabled = false;
      }
    });

    verifyForm.addEventListener("submit", async e => {
      e.preventDefault();
      showBox(errBox, "");
      showBox(infoBox, "");
      if (timers.isExpired()) {
        showBox(errBox, "This OTP expired. Click 'Send / Resend OTP' for a new code.");
        return;
      }
      let target = "";
      if (channel === "email") {
        if (!setError(vEmail, rules.email(vEmail.value))) return;
        target = vEmail.value.trim().toLowerCase();
      } else {
        const ph = toE164(vPhone.value, vCC ? vCC.value : "+91");
        if (!setError(vPhone, ph.ok ? "" : ph.error)) return;
        target = ph.value;
      }
      if (!setError(vCode, rules.otp(vCode.value))) return;

      const label = submitBtn.innerHTML;
      busy(submitBtn, true);
      try {
        if (usingSupabase) {
          const data = channel === "email"
            ? await SupabaseAuth.verifyEmailOtp(target, vCode.value.trim())
            : await SupabaseAuth.verifyPhoneOtp(target, vCode.value.trim());
          await SupabaseAuth.syncAndStoreSession(data.session, true);
          timers.stop();
          toast("Verified successfully!", "success");
          setTimeout(() => { location.href = "dashboard.html"; }, 500);
          return;
        }
        const payload = {
          channel,
          purpose: vPurpose.value,
          otp: vCode.value.trim(),
          ...(channel === "email" ? { email: target } : { phone_number: target }),
        };
        const res = await Api.verifyOtp(payload);
        if (res.token) {
          Api.setSession(res.token, res.user, true, res.refresh_token || null);
          if (typeof SupabaseAuth !== "undefined") SupabaseAuth.markProvider("local", true);
        }
        timers.stop();
        toast(res.message || "Verified successfully!", "success");
        setTimeout(() => { location.href = "dashboard.html"; }, 500);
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
