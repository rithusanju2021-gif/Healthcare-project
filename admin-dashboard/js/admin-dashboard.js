/* ==========================================================================
   admin-dashboard.js — live monitoring dashboard using real backend DB data.
   Unavailable metrics show "N/A" rather than misleading zeros.
   ========================================================================== */
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmtDate = iso => {
    if (!iso) return "Never";
    const d = new Date(iso);
    return isNaN(d) ? "—" : d.toLocaleString(undefined, { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
  };

  if (!AdminApi.isAuthenticated()) {
    location.replace("login.html");
    return;
  }

  const charts = {};
  const destroyChart = id => {
    if (charts[id]) { charts[id].destroy(); delete charts[id]; }
  };

  function renderChart(canvasId, config) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    destroyChart(canvasId);
    if (typeof Chart === "undefined") {
      canvas.parentElement.innerHTML = '<p class="empty-note">Chart library unavailable offline. See tables below for exact values.</p>';
      return;
    }
    charts[canvasId] = new Chart(canvas, config);
  }

  function toast(msg, type = "") {
    const el = document.createElement("div");
    el.className = "toast " + type;
    el.textContent = msg;
    $("#toastStack").appendChild(el);
    setTimeout(() => el.remove(), 4000);
  }

  function showError(msg) {
    const box = $("#globalAlert");
    box.querySelector("span").textContent = msg || "";
    box.hidden = !msg;
  }

  function handleAuthErr(err) {
    if (err && err.status === 401) {
      AdminApi.clearSession();
      location.replace("login.html");
      return true;
    }
    showError(err.message || "Failed to load data.");
    return false;
  }

  const kpiCard = (label, value, meta = "", isNA = false) =>
    `<div class="kpi"><span class="label">${esc(label)}</span><span class="value${isNA ? " na" : ""}">${esc(value)}</span><span class="meta">${esc(meta)}</span></div>`;

  /* ---------- Modal helpers ---------- */
  document.addEventListener("click", e => {
    const closeBtn = e.target.closest("[data-close]");
    if (closeBtn) { document.getElementById(closeBtn.dataset.close).hidden = true; }
    if (e.target.classList.contains("modal-backdrop")) e.target.hidden = true;
  });

  /* ---------- Navigation ---------- */
  const META = {
    overview: ["Overview", "Key metrics across users, chats, languages, AI engines, and feedback."],
    analytics: ["Usage & Languages", "Daily, weekly, and monthly trends plus all 6 supported Indian languages."],
    diseases: ["Disease Insights", "Most searched diseases, chat inquiries, and catalog categories."],
    ai: ["AI Performance", "Groq GPT-OSS 120B, Gemini & OpenAI success rates, latency, and local NLP fallback."],
    feedback: ["User Feedback", "Ratings and comments submitted by users."],
    users: ["Registered Users", "Privacy-masked account directory separated from private chat content."],
    moderation: ["Moderation & Retention", "Reason-logged conversation inspection and retention purge controls."],
    audit: ["Audit Logs", "Immutable log of admin logins, content updates, and conversation access."],
    content: ["Knowledge Base", "Manage diseases, FAQs, health info, sources, and languages."],
  };

  let activeSection = "overview";
  let activeKb = "diseases";
  let kbRows = [];
  let kbEditing = null;

  function switchSection(sec) {
    activeSection = sec;
    $$(".nav-item").forEach(b => b.classList.toggle("active", b.dataset.section === sec));
    $$(".section").forEach(s => s.classList.toggle("active", s.id === `sec-${sec}`));
    const [title, sub] = META[sec] || [sec, ""];
    $("#pageTitle").textContent = title;
    $("#pageSubtitle").textContent = sub;
    $("#sidebar").classList.remove("open");
    showError("");
    loadCurrent();
  }

  $("#navMenu").addEventListener("click", e => {
    const b = e.target.closest("[data-section]");
    if (b) switchSection(b.dataset.section);
  });
  $("#menuBtn").addEventListener("click", () => $("#sidebar").classList.toggle("open"));
  $("#refreshBtn").addEventListener("click", loadCurrent);

  $("#logoutBtn").addEventListener("click", async () => {
    try { await AdminApi.logout(); } catch { /* clear locally regardless */ }
    AdminApi.clearSession();
    location.replace("login.html");
  });

  function loadCurrent() {
    switch (activeSection) {
      case "overview": return loadOverview();
      case "analytics": return loadAnalytics();
      case "diseases": return loadDiseases();
      case "ai": return loadAI();
      case "feedback": return loadFeedback();
      case "users": return loadUsers();
      case "moderation": return loadModeration();
      case "audit": return loadAudit();
      case "content": return loadKb(activeKb);
    }
  }

  /* ---------- 1. Overview ---------- */
  async function loadOverview() {
    try {
      const [dash, an, chat] = await Promise.all([
        AdminApi.dashboard(),
        AdminApi.analytics(),
        AdminApi.chatStats(),
      ]);
      const s = dash.stats;
      const aiRate = s.ai_success_rate_percent !== null ? `${s.ai_success_rate_percent}%` : "N/A";
      const avgRating = s.average_rating !== null ? `${s.average_rating} / 5` : "N/A";

      $("#overviewKpis").innerHTML = [
        kpiCard("Registered Users", s.total_registered_users, `${s.verified_phone_users} phone-verified`),
        kpiCard("Active Users (30d)", s.active_users_tracking_available ? s.total_active_users : "N/A",
          s.active_users_tracking_available ? "Active in last 30 days" : "No activity timestamps yet", !s.active_users_tracking_available),
        kpiCard("Total Conversations", s.total_conversations, `${s.total_user_messages} user questions`),
        kpiCard("Today's Questions", s.usage_counts.daily, `${s.usage_counts.weekly} (7d) · ${s.usage_counts.monthly} (30d)`),
        kpiCard("AI API Success Rate", aiRate, `${s.ai_api_success} ok / ${s.ai_api_failure} fail`, s.ai_success_rate_percent === null),
        kpiCard("Local NLP Fallbacks", s.nlp_fallback_count, "Automatic fallback count"),
        kpiCard("User Rating", avgRating, `${s.total_feedback} rating(s)`, s.average_rating === null),
        kpiCard("Emergency Alerts", s.emergency_alerts, "Flagged user messages"),
      ].join("");

      const daily = an.usage.daily;
      $("#noteDailyUsage").hidden = an.data_available.usage;
      renderChart("chartDailyUsage", {
        type: "line",
        data: {
          labels: daily.map(d => d.period.slice(5)),
          datasets: [{
            label: "Questions",
            data: daily.map(d => d.count),
            borderColor: "#1d4ed8",
            backgroundColor: "rgba(29,78,216,.12)",
            fill: true,
            tension: 0.25,
          }],
        },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } },
      });

      const langs = an.language_usage;
      const hasLangs = langs.some(l => l.count > 0);
      $("#noteLanguagesOverview").hidden = hasLangs;
      renderChart("chartLanguagesOverview", {
        type: "doughnut",
        data: {
          labels: langs.map(l => l.name),
          datasets: [{
            data: langs.map(l => l.count),
            backgroundColor: ["#1d4ed8", "#0d9488", "#d97706", "#7c3aed", "#dc2626", "#16a34a"],
          }],
        },
        options: { responsive: true, maintainAspectRatio: false },
      });

      $("#overviewChatSummary").innerHTML = `<div class="summary-list">
        <div class="summary-row"><span>Total conversations</span><strong>${esc(chat.total_conversations)}</strong></div>
        <div class="summary-row"><span>Total messages (user + AI)</span><strong>${esc(chat.total_messages)}</strong></div>
        <div class="summary-row"><span>Avg messages / conversation</span><strong>${chat.avg_messages_per_conversation !== null ? esc(chat.avg_messages_per_conversation) : "N/A"}</strong></div>
        <div class="summary-row"><span>Emergency detections</span><strong>${esc(chat.emergency_detections)}</strong></div>
      </div>`;

      const users = dash.recent_users || [];
      $("#overviewRecentUsers").innerHTML = users.length
        ? `<div class="table-scroll"><table class="data"><thead><tr><th>Name</th><th>Contact</th><th>Verified</th><th>Joined</th></tr></thead><tbody>
          ${users.map(u => `<tr><td>${esc(u.name)}</td><td>${esc(u.phone_masked || u.email || "—")}</td>
            <td>${u.is_phone_verified ? '<span class="tag green">Verified</span>' : '<span class="tag">Email / Pending</span>'}</td>
            <td>${esc(fmtDate(u.created_at))}</td></tr>`).join("")}</tbody></table></div>`
        : '<p class="empty-note">No registered user accounts yet.</p>';
    } catch (err) { handleAuthErr(err); }
  }

  /* ---------- 2. Usage & Languages ---------- */
  $("#analyticsDaysFilter").addEventListener("change", loadAnalytics);
  async function loadAnalytics() {
    try {
      const days = $("#analyticsDaysFilter").value || "14";
      const [an, chat, clin] = await Promise.all([
        AdminApi.analytics(days),
        AdminApi.chatStats(),
        AdminApi.clinicalAnalytics().catch(() => null),
      ]);
      $("#analyticsKpis").innerHTML = [
        kpiCard("Daily Questions", chat.usage_summary.daily, "Last 24 hours"),
        kpiCard("Weekly Questions", chat.usage_summary.weekly, "Last 7 days"),
        kpiCard("Monthly Questions", chat.usage_summary.monthly, "Last 30 days"),
        kpiCard("Total Questions", chat.total_user_questions, "All recorded history"),
      ].join("");

      renderChart("chartWeeklyUsage", {
        type: "bar",
        data: {
          labels: an.usage.weekly.map(w => w.period.slice(5)),
          datasets: [{ label: "Questions", data: an.usage.weekly.map(w => w.count), backgroundColor: "#0d9488", borderRadius: 6 }],
        },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } },
      });

      renderChart("chartMonthlyUsage", {
        type: "bar",
        data: {
          labels: an.usage.monthly.map(m => m.period),
          datasets: [{ label: "Questions", data: an.usage.monthly.map(m => m.count), backgroundColor: "#1d4ed8", borderRadius: 6 }],
        },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } },
      });

      renderChart("chartRegistrations", {
        type: "line",
        data: {
          labels: an.registrations.daily.map(d => d.period.slice(5)),
          datasets: [{ label: "New Users", data: an.registrations.daily.map(d => d.count), borderColor: "#16a34a", backgroundColor: "rgba(22,163,74,.12)", fill: true, tension: 0.25 }],
        },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } },
      });

      $("#languageTableWrap").innerHTML = `<div class="table-scroll"><table class="data">
        <thead><tr><th>Language</th><th>Code</th><th>User Questions</th></tr></thead><tbody>
        ${an.language_usage.map(l => `<tr><td>${esc(l.name)}</td><td><code>${esc(l.code)}</code></td><td><strong>${esc(l.count)}</strong></td></tr>`).join("")}
        </tbody></table></div>`;

      const qs = chat.top_questions || [];
      $("#topQuestionsWrap").innerHTML = qs.length
        ? `<div class="table-scroll"><table class="data"><thead><tr><th>Normalized Question</th><th>Count</th></tr></thead><tbody>
          ${qs.map(q => `<tr><td>${esc(q.question)}</td><td><strong>${esc(q.count)}</strong></td></tr>`).join("")}</tbody></table></div>`
        : '<p class="empty-note">No health questions asked yet.</p>';

      if (clin && $("#clinicalAlertsWrap")) {
        const ea = clin.emergency_alerts || { total: 0, medical_emergency: 0, self_harm: 0, by_category: [] };
        $("#clinicalAlertsWrap").innerHTML = `<div class="summary-list">
          <div class="summary-row"><span>Total emergency alerts</span><strong>${esc(ea.total)}</strong></div>
          <div class="summary-row"><span>Medical emergencies</span><strong>${esc(ea.medical_emergency)}</strong></div>
          <div class="summary-row"><span>Self-harm alerts (Tele-MANAS 14416)</span><strong>${esc(ea.self_harm)}</strong></div>
        </div>` + (ea.by_category.length ? `<div style="margin-top:.65rem">${ea.by_category.map(c => `<span class="tag red" style="margin-right:.35rem">${esc(c.category)}: ${esc(c.count)}</span>`).join("")}</div>` : "");

        const syms = clin.top_symptom_categories || [];
        $("#clinicalSymptomsWrap").innerHTML = syms.length
          ? `<div class="table-scroll"><table class="data"><thead><tr><th>Category</th><th>Count</th></tr></thead><tbody>
            ${syms.map(s => `<tr><td>${esc(s.category)}</td><td><strong>${esc(s.count)}</strong></td></tr>`).join("")}</tbody></table></div>`
          : '<p class="empty-note">No symptom consultations logged yet.</p>';

        const conds = clin.top_preliminary_conditions || [];
        $("#clinicalConditionsWrap").innerHTML = conds.length
          ? `<div class="table-scroll"><table class="data"><thead><tr><th>Condition</th><th>Count</th></tr></thead><tbody>
            ${conds.map(c => `<tr><td>${esc(c.name)}</td><td><strong>${esc(c.count)}</strong></td></tr>`).join("")}</tbody></table></div>`
          : '<p class="empty-note">No preliminary condition rankings logged yet.</p>';

        const specs = clin.top_recommended_specialists || [];
        $("#clinicalSpecialistsWrap").innerHTML = specs.length
          ? `<div class="table-scroll"><table class="data"><thead><tr><th>Specialist</th><th>Count</th></tr></thead><tbody>
            ${specs.map(s => `<tr><td>${esc(s.specialist)}</td><td><strong>${esc(s.count)}</strong></td></tr>`).join("")}</tbody></table></div>`
          : '<p class="empty-note">No specialist recommendations logged yet.</p>';
      }
    } catch (err) { handleAuthErr(err); }
  }

  /* ---------- 3. Disease Insights ---------- */
  async function loadDiseases() {
    try {
      const d = await AdminApi.diseaseStats();
      $("#diseaseKpis").innerHTML = [
        kpiCard("Tracked Queries", d.total_disease_queries, d.tracking_available ? "Searches + detail views + chat" : "No events tracked yet"),
        kpiCard("Chat Inquiries", d.by_source.chat || 0, "Disease-matched chat replies"),
        kpiCard("Directory Searches", d.by_source.search || 0, "From /api/diseases/search"),
        kpiCard("Detail Views", d.by_source.detail || 0, "From /api/disease/{id}"),
      ].join("");

      $("#noteTopDiseases").hidden = d.top_diseases.length > 0;
      renderChart("chartTopDiseases", {
        type: "bar",
        data: {
          labels: d.top_diseases.map(x => x.name),
          datasets: [{ label: "Queries", data: d.top_diseases.map(x => x.count), backgroundColor: "#1d4ed8", borderRadius: 6 }],
        },
        options: { indexAxis: "y", responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { x: { beginAtZero: true, ticks: { precision: 0 } } } },
      });

      renderChart("chartDiseaseCategories", {
        type: "bar",
        data: {
          labels: d.catalog_by_category.map(c => c.category),
          datasets: [{ label: "Diseases", data: d.catalog_by_category.map(c => c.count), backgroundColor: "#0d9488", borderRadius: 6 }],
        },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } },
      });

      $("#topDiseasesTable").innerHTML = d.top_diseases.length
        ? `<div class="table-scroll"><table class="data"><thead><tr><th>Disease</th><th>Inquiries</th></tr></thead><tbody>
          ${d.top_diseases.map(x => `<tr><td>${esc(x.name)}</td><td><strong>${esc(x.count)}</strong></td></tr>`).join("")}</tbody></table></div>`
        : '<p class="empty-note">No disease inquiries logged yet.</p>';

      $("#unmatchedQueriesTable").innerHTML = d.unmatched_queries.length
        ? `<div class="table-scroll"><table class="data"><thead><tr><th>Query</th><th>Count</th></tr></thead><tbody>
          ${d.unmatched_queries.map(x => `<tr><td>${esc(x.query)}</td><td>${esc(x.count)}</td></tr>`).join("")}</tbody></table></div>`
        : '<p class="empty-note">No unmatched searches recorded.</p>';
    } catch (err) { handleAuthErr(err); }
  }

  /* ---------- 4. AI Performance ---------- */
  $("#aiDaysFilter").addEventListener("change", loadAI);
  async function loadAI() {
    try {
      const days = $("#aiDaysFilter").value;
      const ai = await AdminApi.aiPerformance(days);
      const rateStr = ai.ai_success_rate_percent !== null ? `${ai.ai_success_rate_percent}%` : "N/A";
      const latStr = ai.avg_ai_latency_ms !== null ? `${ai.avg_ai_latency_ms} ms` : "N/A";

      const groq = (ai.providers && ai.providers.groq) || { attempts: 0, success: 0, failure: 0, success_rate_percent: null, avg_latency_ms: null };
      const groqRate = groq.success_rate_percent !== null ? `${groq.success_rate_percent}%` : "N/A";
      $("#aiKpis").innerHTML = [
        kpiCard("AI API Attempts", ai.ai_api_attempts, "Groq + Gemini + OpenAI calls"),
        kpiCard("Groq Success Rate", groqRate, `${groq.success} ok / ${groq.failure} err · GPT-OSS 120B`, groq.success_rate_percent === null),
        kpiCard("Overall Success Rate", rateStr, ai.notes.ai_success_rate || `${ai.ai_api_success} ok / ${ai.ai_api_failure} failed`, ai.ai_success_rate_percent === null),
        kpiCard("Avg AI Latency", latStr, ai.notes.avg_ai_latency_ms || "Response duration", ai.avg_ai_latency_ms === null),
        kpiCard("Local NLP Fallback", ai.local_nlp_fallback_count, `${ai.local_nlp_direct_count} direct NLP answers`),
      ].join("");

      $("#noteAiBreakdown").hidden = ai.telemetry_available;
      renderChart("chartAiBreakdown", {
        type: "doughnut",
        data: {
          labels: ["AI Success", "AI Failure", "NLP Fallback", "NLP Direct", "Safety Only"],
          datasets: [{
            data: [ai.ai_api_success, ai.ai_api_failure, ai.local_nlp_fallback_count, ai.local_nlp_direct_count, ai.safety_only_count],
            backgroundColor: ["#16a34a", "#dc2626", "#d97706", "#1d4ed8", "#64748b"],
          }],
        },
        options: { responsive: true, maintainAspectRatio: false },
      });

      const provs = Object.entries(ai.providers);
      $("#aiProviderTable").innerHTML = `<div class="table-scroll"><table class="data">
        <thead><tr><th>Provider</th><th>Attempts</th><th>Success</th><th>Failure</th><th>Success %</th><th>Avg Latency</th></tr></thead><tbody>
        ${provs.map(([name, p]) => `<tr><td><strong>${esc(name.toUpperCase())}</strong></td><td>${p.attempts}</td><td>${p.success}</td><td>${p.failure}</td>
          <td>${p.success_rate_percent !== null ? `${p.success_rate_percent}%` : "N/A"}</td>
          <td>${p.avg_latency_ms !== null ? `${p.avg_latency_ms} ms` : "N/A"}</td></tr>`).join("")}
        </tbody></table></div>`;

      const fails = ai.failure_breakdown || [];
      $("#aiFailuresTable").innerHTML = fails.length
        ? `<div class="table-scroll"><table class="data"><thead><tr><th>Error Type</th><th>Occurrences</th></tr></thead><tbody>
          ${fails.map(f => `<tr><td>${esc(f.error_type)}</td><td>${esc(f.count)}</td></tr>`).join("")}</tbody></table></div>`
        : '<p class="empty-note">No external AI API failures recorded.</p>';
    } catch (err) { handleAuthErr(err); }
  }

  /* ---------- 5. Feedback ---------- */
  async function loadFeedback() {
    try {
      const fb = await AdminApi.feedback();
      $("#feedbackKpis").innerHTML = [
        kpiCard("Total Ratings", fb.total_feedback, fb.feedback_available ? "Submitted by users" : "No feedback yet"),
        kpiCard("Average Rating", fb.average_rating !== null ? `${fb.average_rating} / 5` : "N/A",
          fb.average_rating !== null ? "Across all responses" : "Awaiting first submission", fb.average_rating === null),
      ].join("");

      $("#noteRatings").hidden = fb.feedback_available;
      renderChart("chartRatings", {
        type: "bar",
        data: {
          labels: ["1★", "2★", "3★", "4★", "5★"],
          datasets: [{ label: "Count", data: [1, 2, 3, 4, 5].map(r => fb.rating_distribution[String(r)] || 0), backgroundColor: "#f59e0b", borderRadius: 6 }],
        },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } },
      });

      $("#feedbackTable").innerHTML = fb.items.length
        ? `<div class="table-scroll"><table class="data"><thead><tr><th>Rating</th><th>User</th><th>Lang</th><th>Comment</th><th>When</th></tr></thead><tbody>
          ${fb.items.map(f => `<tr><td><span class="tag amber">${esc(f.rating)}★</span></td><td>${esc(f.user_label)}</td><td><code>${esc(f.language)}</code></td>
            <td>${esc(f.comment || "—")}</td><td>${esc(fmtDate(f.created_at))}</td></tr>`).join("")}</tbody></table></div>`
        : '<p class="empty-note">No feedback comments submitted yet.</p>';
    } catch (err) { handleAuthErr(err); }
  }

  /* ---------- 6. Users ---------- */
  let cachedUsers = [];
  function renderUsersTable() {
    const q = (($("#userSearchInput") && $("#userSearchInput").value) || "").trim().toLowerCase();
    const items = q
      ? cachedUsers.filter(u => `${u.name || ""} ${u.email || ""} ${u.phone_masked || ""} ${u.role || ""} ${u.is_active ? "active" : "disabled"}`.toLowerCase().includes(q))
      : cachedUsers;
    $("#usersCountBadge").textContent = `${items.length} shown / ${cachedUsers.length} total`;
    $("#usersTable").innerHTML = items.length
      ? `<div class="table-scroll"><table class="data">
        <thead><tr><th>ID</th><th>Name</th><th>Email</th><th>Mobile</th><th>Verified</th><th>Role</th><th>Status</th><th>Chats</th><th>Last Active</th><th></th></tr></thead><tbody>
        ${items.map(u => `<tr>
          <td>#${esc(u.id)}</td><td>${esc(u.name)}</td><td>${esc(u.email || "—")}</td>
          <td>${esc(u.phone_masked || "—")}</td>
          <td>${(u.is_phone_verified || u.is_email_verified) ? '<span class="tag green">Yes</span>' : '<span class="tag">No</span>'}</td>
          <td><span class="tag ${u.role === "admin" ? "blue" : ""}">${esc(u.role)}</span></td>
          <td>${u.is_active ? '<span class="tag green">Active</span>' : '<span class="tag red">Disabled</span>'}</td>
          <td>${esc(u.conversation_count ?? 0)}</td>
          <td>${esc(fmtDate(u.last_active_at))}</td>
          <td class="actions">${u.role !== "admin" ? `<button class="btn ${u.is_active ? "btn-danger" : "btn-secondary"} btn-sm" data-toggle-user="${esc(u.id)}" data-next-state="${u.is_active ? "0" : "1"}" type="button">${u.is_active ? "Disable" : "Activate"}</button>` : ""}</td></tr>`).join("")}
        </tbody></table></div>`
      : '<p class="empty-note">No matching users found.</p>';
  }
  $("#userSearchInput") && $("#userSearchInput").addEventListener("input", renderUsersTable);
  async function loadUsers() {
    try {
      const res = await AdminApi.users();
      cachedUsers = res.users || [];
      renderUsersTable();
    } catch (err) { handleAuthErr(err); }
  }

  $("#usersTable").addEventListener("click", async e => {
    const b = e.target.closest("[data-toggle-user]");
    if (!b) return;
    const id = b.dataset.toggleUser;
    const activate = b.dataset.nextState === "1";
    const reason = window.prompt(`Reason to ${activate ? "activate" : "disable"} user #${id} (optional):`) ?? null;
    if (reason === null) return;
    try {
      await AdminApi.updateUserStatus(id, activate, reason);
      toast(`User #${id} ${activate ? "activated" : "disabled"}.`, "success");
      loadUsers();
    } catch (err) { handleAuthErr(err); }
  });

  /* ---------- 7. Moderation & Retention ---------- */
  $("#onlyEmergencyChk").addEventListener("change", loadModeration);
  async function loadModeration() {
    try {
      const onlyEm = $("#onlyEmergencyChk").checked;
      const res = await AdminApi.moderationList(onlyEm);
      const items = res.items || [];
      $("#moderationTable").innerHTML = items.length
        ? `<div class="table-scroll"><table class="data">
          <thead><tr><th>Session</th><th>User</th><th>Lang</th><th>Msgs</th><th>Flags</th><th>Updated</th><th></th></tr></thead><tbody>
          ${items.map(s => `<tr>
            <td><code>${esc(s.session_id)}</code></td><td>${esc(s.user_label)}</td><td><code>${esc(s.language)}</code></td>
            <td>${esc(s.message_count)}</td>
            <td>${s.has_emergency ? '<span class="tag red">Emergency</span> ' : ""}${s.safety_flags.map(f => `<span class="tag amber">${esc(f)}</span>`).join(" ") || "—"}</td>
            <td>${esc(fmtDate(s.updated_at))}</td>
            <td class="actions">
              <button class="btn btn-secondary btn-sm" data-review="${esc(s.session_id)}" type="button">Inspect</button>
              <button class="btn btn-danger btn-sm" data-del-conv="${esc(s.session_id)}" type="button">Delete</button>
            </td></tr>`).join("")}
          </tbody></table></div>`
        : '<p class="empty-note">No conversations match the current filter.</p>';
    } catch (err) { handleAuthErr(err); }
  }

  $("#moderationTable").addEventListener("click", async e => {
    const revBtn = e.target.closest("[data-review]");
    if (revBtn) {
      const sid = revBtn.dataset.review;
      const reason = window.prompt("Enter moderation reason (min 5 chars). This access will be permanently logged:");
      if (!reason || reason.trim().length < 5) {
        if (reason !== null) toast("Reason must be at least 5 characters.", "error");
        return;
      }
      try {
        const res = await AdminApi.reviewConversation(sid, reason.trim());
        const conv = res.conversation;
        $("#modModalTitle").textContent = `Session ${conv.session_id} (${conv.user_label})`;
        $("#modModalBody").innerHTML = `<p class="hint" style="margin-top:0">Access logged with reason: <strong>${esc(reason.trim())}</strong></p>
          <div class="transcript">${(conv.messages || []).map(m => `<div class="turn ${m.role === "user" ? "user" : ""}">
            <div class="turn-meta"><strong>${m.role === "user" ? "User" : "Assistant (" + esc(m.engine) + ")"}</strong><span>${esc(fmtDate(m.created_at))}</span></div>
            <div style="white-space:pre-wrap">${esc(m.content)}</div></div>`).join("")}</div>`;
        $("#modModal").hidden = false;
        toast("Conversation opened & audit log recorded.", "success");
      } catch (err) { handleAuthErr(err); }
      return;
    }

    const delBtn = e.target.closest("[data-del-conv]");
    if (delBtn) {
      const sid = delBtn.dataset.delConv;
      const reason = window.prompt(`Enter deletion reason for session ${sid} (min 5 chars):`);
      if (!reason || reason.trim().length < 5) {
        if (reason !== null) toast("Reason must be at least 5 characters.", "error");
        return;
      }
      if (!window.confirm(`Permanently delete conversation ${sid}?`)) return;
      try {
        await AdminApi.deleteConversation(sid, reason.trim());
        toast("Conversation deleted and logged.", "success");
        loadModeration();
      } catch (err) { handleAuthErr(err); }
    }
  });

  $("#previewPurgeBtn").addEventListener("click", async () => {
    try {
      const days = parseInt($("#retentionDays").value, 10) || 90;
      const res = await AdminApi.previewRetention(days);
      $("#retentionResult").textContent = `${res.matching_conversations} conversation(s) older than ${res.retention_days} days (before ${fmtDate(res.cutoff_iso)}).`;
    } catch (err) { handleAuthErr(err); }
  });

  $("#runPurgeBtn").addEventListener("click", async () => {
    const days = parseInt($("#retentionDays").value, 10) || 90;
    const reason = window.prompt(`Enter reason for purging conversations older than ${days} days:`);
    if (!reason || reason.trim().length < 5) {
      if (reason !== null) toast("Reason must be at least 5 characters.", "error");
      return;
    }
    if (!window.confirm(`Permanently delete ALL conversations older than ${days} days?`)) return;
    try {
      const res = await AdminApi.purgeRetention(days, reason.trim());
      $("#retentionResult").textContent = `Purged ${res.deleted_conversations} conversation(s) (${res.deleted_messages} messages). Audit log recorded.`;
      toast("Retention purge completed.", "success");
      loadModeration();
    } catch (err) { handleAuthErr(err); }
  });

  /* ---------- 8. Audit Logs ---------- */
  $("#auditActionFilter").addEventListener("change", loadAudit);
  async function loadAudit() {
    try {
      const action = $("#auditActionFilter").value;
      const res = await AdminApi.auditLogs(action);
      const items = res.items || [];
      $("#auditTable").innerHTML = items.length
        ? `<div class="table-scroll"><table class="data">
          <thead><tr><th>When</th><th>Admin</th><th>Action</th><th>Target</th><th>Reason</th><th>IP</th></tr></thead><tbody>
          ${items.map(l => `<tr><td>${esc(fmtDate(l.created_at))}</td><td>${esc(l.admin_email || "—")}</td>
            <td><code>${esc(l.action)}</code></td><td>${esc(l.target_type)}${l.target_id ? " #" + esc(l.target_id) : ""}</td>
            <td>${esc(l.reason || "—")}</td><td>${esc(l.ip_address || "—")}</td></tr>`).join("")}
          </tbody></table></div>`
        : '<p class="empty-note">No audit events recorded for this filter.</p>';
    } catch (err) { handleAuthErr(err); }
  }

  /* ---------- 9. Knowledge Base CRUD ---------- */
  const KB_DEFS = {
    diseases: { title: "Diseases", cols: ["name", "category", "description"],
      fields: [
        { k: "name", l: "Name", req: 1 }, { k: "category", l: "Category", req: 1 },
        { k: "description", l: "Short description", t: "textarea", req: 1 },
        { k: "symptoms", l: "Symptoms (one per line)", t: "lines" },
        { k: "prevention", l: "Prevention (one per line)", t: "lines" },
      ] },
    faqs: { title: "FAQs", cols: ["question", "language"],
      fields: [
        { k: "question", l: "Question", req: 1 }, { k: "answer", l: "Answer", t: "textarea", req: 1 },
        { k: "language", l: "Language code (en/ta/hi/te/ml/kn)", req: 1 },
      ] },
    "health-info": { title: "Health Info", cols: ["title", "category", "language", "content"],
      fields: [
        { k: "title", l: "Title", req: 1 }, { k: "category", l: "Category" },
        { k: "language", l: "Language code (en/ta/hi/te/ml/kn)", req: 1 },
        { k: "content", l: "Content", t: "textarea", req: 1 },
      ] },
    sources: { title: "Sources", cols: ["name", "url"],
      fields: [
        { k: "name", l: "Source name", req: 1 }, { k: "url", l: "URL (https://…)", req: 1 },
        { k: "description", l: "Description", t: "textarea" },
      ] },
    languages: { title: "Languages", cols: ["code", "name", "enabled"],
      fields: [
        { k: "code", l: "Code (e.g. ta)", req: 1 }, { k: "name", l: "Name", req: 1 },
        { k: "enabled", l: "Enabled", t: "check" },
      ] },
  };

  $("#kbTabs").addEventListener("click", e => {
    const b = e.target.closest("[data-kb]");
    if (!b) return;
    activeKb = b.dataset.kb;
    $$(".subtab", $("#kbTabs")).forEach(t => t.classList.toggle("active", t.dataset.kb === activeKb));
    loadKb(activeKb);
  });

  async function loadKb(res) {
    const def = KB_DEFS[res];
    $("#kbTitle").textContent = def.title;
    try {
      const data = await AdminApi.listResource(res);
      kbRows = data.items || [];
      $("#kbTableWrap").innerHTML = kbRows.length
        ? `<div class="table-scroll"><table class="data"><thead><tr>${def.cols.map(c => `<th>${esc(c)}</th>`).join("")}<th></th></tr></thead><tbody>
          ${kbRows.map(r => `<tr>${def.cols.map(c => `<td>${esc(typeof r[c] === "boolean" ? (r[c] ? "Yes" : "No") : r[c])}</td>`).join("")}
            <td class="actions"><button class="btn btn-secondary btn-sm" data-kb-edit="${esc(r.id)}" type="button">Edit</button>
            <button class="btn btn-danger btn-sm" data-kb-del="${esc(r.id)}" type="button">Delete</button></td></tr>`).join("")}
          </tbody></table></div>`
        : '<p class="empty-note">No entries yet.</p>';
    } catch (err) { handleAuthErr(err); }
  }

  function openKbForm(row) {
    const def = KB_DEFS[activeKb];
    kbEditing = row;
    $("#kbModalTitle").textContent = (row ? "Edit " : "Add ") + def.title;
    $("#kbFormFields").innerHTML = def.fields.map(f => {
      const val = row ? row[f.k] : (f.k === "language" ? "en" : "");
      if (f.t === "check") return `<div class="field"><label><input type="checkbox" id="kf_${f.k}" ${(row ? val : true) ? "checked" : ""}> ${esc(f.l)}</label></div>`;
      if (f.t === "textarea") return `<div class="field"><label for="kf_${f.k}">${esc(f.l)}</label><textarea id="kf_${f.k}" ${f.req ? "required" : ""}>${esc(val)}</textarea></div>`;
      if (f.t === "lines") return `<div class="field"><label for="kf_${f.k}">${esc(f.l)}</label><textarea id="kf_${f.k}">${esc(Array.isArray(val) ? val.join("\n") : (val || ""))}</textarea></div>`;
      return `<div class="field"><label for="kf_${f.k}">${esc(f.l)}</label><input id="kf_${f.k}" type="text" value="${esc(val || "")}" ${f.req ? "required" : ""}></div>`;
    }).join("");
    $("#kbModal").hidden = false;
  }

  $("#kbAddBtn").addEventListener("click", () => openKbForm(null));
  $("#kbTableWrap").addEventListener("click", async e => {
    const eb = e.target.closest("[data-kb-edit]");
    if (eb) {
      const row = kbRows.find(x => String(x.id) === eb.dataset.kbEdit);
      if (row) openKbForm(row);
      return;
    }
    const dbBtn = e.target.closest("[data-kb-del]");
    if (dbBtn) {
      if (!window.confirm("Delete this entry permanently?")) return;
      try {
        await AdminApi.deleteResource(activeKb, dbBtn.dataset.kbDel);
        toast("Entry deleted.", "success");
        loadKb(activeKb);
      } catch (err) { handleAuthErr(err); }
    }
  });

  $("#kbForm").addEventListener("submit", async e => {
    e.preventDefault();
    const def = KB_DEFS[activeKb];
    const payload = {};
    for (const f of def.fields) {
      const el = document.getElementById("kf_" + f.k);
      payload[f.k] = f.t === "check" ? el.checked
        : f.t === "lines" ? el.value.split("\n").map(s => s.trim()).filter(Boolean)
        : el.value.trim();
    }
    try {
      kbEditing
        ? await AdminApi.updateResource(activeKb, kbEditing.id, payload)
        : await AdminApi.createResource(activeKb, payload);
      $("#kbModal").hidden = true;
      toast("Saved successfully.", "success");
      loadKb(activeKb);
    } catch (err) { handleAuthErr(err); }
  });

  /* ---------- Init ---------- */
  (async () => {
    try {
      const [me, health] = await Promise.all([AdminApi.me(), AdminApi.health().catch(() => null)]);
      $("#adminName").textContent = me.admin.name || "Administrator";
      $("#adminEmailDisplay").textContent = me.admin.email || "";
      if (health && health.database_dialect && $("#dbBadge")) {
        $("#dbBadge").textContent = health.database_dialect === "postgresql" ? "Supabase PG" : "SQLite Local";
        $("#dbBadge").hidden = false;
      }
      $("#apiPill").className = "status-pill online";
      $("#apiPill").innerHTML = '<span class="dot"></span> API Connected';
      loadOverview();
    } catch (err) {
      if (!handleAuthErr(err)) {
        $("#apiPill").className = "status-pill offline";
        $("#apiPill").innerHTML = '<span class="dot"></span> API Error';
      }
    }
  })();
})();
