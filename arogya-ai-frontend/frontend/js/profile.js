/* ==========================================================================
   profile.js — profile editor, verification links, password update,
   active sessions / logout-all, and account deletion.
   ========================================================================== */
(() => {
  const { $, toast, confirmDialog, fmtDate } = PHC;
  if (!Api.isLoggedIn()) {
    location.replace("login.html?next=profile.html");
    return;
  }

  const pLang = $("#pLang");
  pLang.innerHTML = Object.entries(LANGUAGES).map(([c, l]) => `<option value="${c}">${l.native} (${l.name})</option>`).join("");

  let hasPassword = true;

  function showAlert(msg) {
    const box = $("#profAlert");
    box.querySelector("span").textContent = msg || "";
    box.hidden = !msg;
  }

  function renderUser(u) {
    $("#pName").value = u.name || "";
    $("#pEmail").value = u.email || "";
    $("#pPhone").value = u.phone_number || "";
    if (u.language && LANGUAGES[u.language]) pLang.value = u.language;
    hasPassword = !!u.has_password;
    $("#curPwGroup").hidden = !hasPassword;

    if (u.email) {
      $("#pEmailBadge").innerHTML = u.is_email_verified
        ? '<span class="badge green">Verified</span>'
        : '<span class="badge amber">Unverified</span>';
      $("#pEmailHint").innerHTML = u.is_email_verified
        ? ""
        : `<a href="verify.html?channel=email&purpose=verify_email&email=${encodeURIComponent(u.email)}">Verify email with OTP</a>`;
    } else {
      $("#pEmailBadge").innerHTML = "";
      $("#pEmailHint").textContent = "Optional — add an email for email login and password recovery.";
    }

    if (u.phone_number) {
      $("#pPhoneBadge").innerHTML = u.is_phone_verified
        ? '<span class="badge green">Verified</span>'
        : '<span class="badge amber">Unverified</span>';
      $("#pPhoneHint").innerHTML = u.is_phone_verified
        ? ""
        : `<a href="verify.html?channel=phone&purpose=verify_phone&phone=${encodeURIComponent(u.phone_number)}">Verify mobile number with OTP</a>`;
    } else {
      $("#pPhoneBadge").innerHTML = "";
      $("#pPhoneHint").textContent = "Optional — add a mobile number for SMS OTP login.";
    }
  }

  async function load() {
    try {
      const data = await Api.sessionInfo();
      renderUser(data.user || {});
      const s = data.session || {};
      $("#sessionMeta").textContent = `${s.active_sessions_count || 1} active session(s). Current session expires ${fmtDate(s.expires_at)}.`;
    } catch (err) {
      if (!Api.handleUnauthorized(err)) showAlert(err.message);
    }
  }

  $("#profileForm").addEventListener("submit", async e => {
    e.preventDefault();
    showAlert("");
    const btn = $("#saveProfBtn");
    btn.disabled = true;
    try {
      const res = await Api.updateProfile({
        name: $("#pName").value.trim(),
        email: $("#pEmail").value.trim(),
        phone_number: $("#pPhone").value.trim(),
        language: pLang.value,
      });
      if (res.user) {
        Api.updateUser(res.user);
        renderUser(res.user);
        if (res.user.language && LANGUAGES[res.user.language]) Lang.set(res.user.language);
        PHC.refreshAuthHeader();
      }
      toast("Profile updated successfully.", "success");
    } catch (err) {
      if (!Api.handleUnauthorized(err)) showAlert(err.message);
    } finally { btn.disabled = false; }
  });

  $("#pwForm").addEventListener("submit", async e => {
    e.preventDefault();
    showAlert("");
    const npw = $("#newPw").value, cpw = $("#confirmNewPw").value;
    if (npw !== cpw) { showAlert("New passwords do not match."); return; }
    const btn = $("#savePwBtn");
    btn.disabled = true;
    try {
      const res = await Api.changePassword({
        current_password: hasPassword ? $("#curPw").value : undefined,
        new_password: npw,
      });
      $("#curPw").value = ""; $("#newPw").value = ""; $("#confirmNewPw").value = "";
      hasPassword = true; $("#curPwGroup").hidden = false;
      toast(res.message || "Password updated.", "success");
    } catch (err) {
      if (!Api.handleUnauthorized(err)) showAlert(err.message);
    } finally { btn.disabled = false; }
  });

  $("#logoutAllBtn").addEventListener("click", async () => {
    if (!await confirmDialog({ title: "Sign out everywhere?", message: "All active sessions across your devices will be revoked.", confirmText: "Sign out all", danger: false })) return;
    try {
      await Api.logoutAll();
      Api.clearSession();
      toast("Signed out from all devices.", "success");
      location.href = "login.html";
    } catch (err) {
      if (!Api.handleUnauthorized(err)) showAlert(err.message);
    }
  });

  $("#deleteAcctBtn").addEventListener("click", async () => {
    let password;
    if (hasPassword) {
      password = window.prompt("Enter your current password to permanently delete your account:");
      if (password === null) return;
    }
    if (!await confirmDialog({ title: "Delete your account?", message: "Your account and all saved chat history will be permanently removed.", confirmText: "Delete account" })) return;
    try {
      await Api.deleteAccount({ confirm: true, password });
      Api.clearSession();
      toast("Account deleted.", "success");
      location.href = "index.html";
    } catch (err) {
      if (!Api.handleUnauthorized(err)) showAlert(err.message);
    }
  });

  load();
})();
