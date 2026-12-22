/* ==========================================================================
   supabase-client.js — browser wrapper around Supabase Auth (Email OTP &
   Phone SMS OTP) with zero secret keys. Falls back honestly when unconfigured.
   ========================================================================== */
const SupabaseAuth = (() => {
  const PROVIDER_KEY = "phc_auth_provider";
  let initPromise = null;
  let client = null;
  let cfg = {
    supabase_auth_enabled: false,
    supabase_url: "",
    supabase_publishable_key: "",
    default_country_code: "+91",
    otp_resend_cooldown_seconds: 60,
    otp_expiry_seconds: 300,
  };

  function _readWindowCfg() {
    const url = (window.AROGYA_SUPABASE_URL || "").trim().replace(/\/+$/, "");
    const key = (window.AROGYA_SUPABASE_PUBLISHABLE_KEY || "").trim();
    return url && key ? { url, key } : null;
  }

  async function init() {
    if (initPromise) return initPromise;
    initPromise = (async () => {
      let winCfg = _readWindowCfg();
      // Always try public backend config for OTP timing defaults / auto-discovery
      try {
        const remote = await Api.publicConfig();
        if (remote) {
          cfg = {
            ...cfg,
            default_country_code: remote.default_country_code || "+91",
            otp_resend_cooldown_seconds: Number(remote.otp_resend_cooldown_seconds) || 60,
            otp_expiry_seconds: Number(remote.otp_expiry_seconds) || 300,
            supabase_auth_enabled: Boolean(remote.supabase_auth_enabled),
            supabase_url: remote.supabase_url || "",
            supabase_publishable_key: remote.supabase_publishable_key || "",
          };
        }
      } catch {
        /* backend offline — rely on window globals if present */
      }

      const finalUrl = (winCfg && winCfg.url) || cfg.supabase_url;
      const finalKey = (winCfg && winCfg.key) || cfg.supabase_publishable_key;
      const hasSdk = typeof window.supabase !== "undefined" && typeof window.supabase.createClient === "function";

      if (finalUrl && finalKey && hasSdk) {
        cfg.supabase_url = finalUrl;
        cfg.supabase_publishable_key = finalKey;
        cfg.supabase_auth_enabled = true;
        client = window.supabase.createClient(finalUrl, finalKey, {
          auth: {
            persistSession: true,
            autoRefreshToken: true,
            detectSessionInUrl: true,
            storage: window.localStorage,
          },
        });
      } else {
        cfg.supabase_auth_enabled = false;
        client = null;
      }
      return cfg;
    })();
    return initPromise;
  }

  const isEnabled = () => Boolean(client && cfg.supabase_auth_enabled);
  const getConfig = () => ({ ...cfg });
  const isSupabaseSession = () =>
    localStorage.getItem(PROVIDER_KEY) === "supabase" || sessionStorage.getItem(PROVIDER_KEY) === "supabase";

  function markProvider(provider, remember = true) {
    localStorage.removeItem(PROVIDER_KEY);
    sessionStorage.removeItem(PROVIDER_KEY);
    if (provider) {
      (remember ? localStorage : sessionStorage).setItem(PROVIDER_KEY, provider);
    }
  }

  async function _ensureClient() {
    await init();
    if (!client) throw new Error("Supabase Auth is not configured for this environment yet.");
    return client;
  }

  async function sendEmailOtp(email, { shouldCreateUser = true, metadata = {} } = {}) {
    const sb = await _ensureClient();
    const { data, error } = await sb.auth.signInWithOtp({
      email,
      options: { shouldCreateUser, data: metadata },
    });
    if (error) throw new Error(error.message || "Could not send Email OTP.");
    return data;
  }

  async function verifyEmailOtp(email, token) {
    const sb = await _ensureClient();
    const { data, error } = await sb.auth.verifyOtp({ email, token, type: "email" });
    if (error) throw new Error(error.message || "Invalid or expired email verification code.");
    if (!data || !data.session) throw new Error("Verification did not return a session.");
    return data;
  }

  async function sendPhoneOtp(phoneE164, { shouldCreateUser = true, metadata = {} } = {}) {
    const sb = await _ensureClient();
    const { data, error } = await sb.auth.signInWithOtp({
      phone: phoneE164,
      options: { channel: "sms", shouldCreateUser, data: metadata },
    });
    if (error) throw new Error(error.message || "Could not send SMS OTP. Check SMS provider configuration.");
    return data;
  }

  async function verifyPhoneOtp(phoneE164, token) {
    const sb = await _ensureClient();
    const { data, error } = await sb.auth.verifyOtp({ phone: phoneE164, token, type: "sms" });
    if (error) throw new Error(error.message || "Invalid or expired SMS verification code.");
    if (!data || !data.session) throw new Error("Verification did not return a session.");
    return data;
  }

  async function signInWithPassword({ email, phone, password }) {
    const sb = await _ensureClient();
    const creds = email ? { email, password } : { phone, password };
    const { data, error } = await sb.auth.signInWithPassword(creds);
    if (error) throw new Error(error.message || "Invalid login credentials.");
    if (!data || !data.session) throw new Error("Login did not return a session.");
    return data;
  }

  async function signUpWithPassword({ email, phone, password, metadata = {} }) {
    const sb = await _ensureClient();
    const payload = email
      ? { email, password, options: { data: metadata } }
      : { phone, password, options: { data: metadata } };
    const { data, error } = await sb.auth.signUp(payload);
    if (error) throw new Error(error.message || "Registration failed.");
    return data;
  }

  async function syncAndStoreSession(sbSession, remember = true, profileOverrides = {}) {
    Api.setSession(sbSession.access_token, {}, remember, sbSession.refresh_token || null);
    markProvider("supabase", remember);
    const syncRes = await Api.supabaseSync(profileOverrides);
    const user = (syncRes && syncRes.user) || {
      name: (sbSession.user && sbSession.user.user_metadata && sbSession.user.user_metadata.full_name) || "Member",
      email: (sbSession.user && sbSession.user.email) || null,
      phone_number: (sbSession.user && sbSession.user.phone) || null,
      role: "user",
    };
    Api.setSession(sbSession.access_token, user, remember, sbSession.refresh_token || null);
    markProvider("supabase", remember);
    return user;
  }

  async function refreshSession() {
    await init();
    if (!client) return null;
    try {
      const { data, error } = await client.auth.refreshSession();
      if (error || !data || !data.session) return null;
      const remember = localStorage.getItem("phc_remember") === "1" || !!localStorage.getItem("phc_token");
      Api.setSession(data.session.access_token, Api.getUser() || {}, remember, data.session.refresh_token || null);
      markProvider("supabase", remember);
      return data.session;
    } catch {
      return null;
    }
  }

  async function signOut() {
    markProvider(null);
    if (client) {
      try { await client.auth.signOut(); } catch { /* ignore */ }
    }
  }

  return {
    init,
    isEnabled,
    getConfig,
    isSupabaseSession,
    markProvider,
    sendEmailOtp,
    verifyEmailOtp,
    sendPhoneOtp,
    verifyPhoneOtp,
    signInWithPassword,
    signUpWithPassword,
    syncAndStoreSession,
    refreshSession,
    signOut,
  };
})();
