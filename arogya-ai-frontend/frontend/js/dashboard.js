/* ==========================================================================
   dashboard.js — personalized user dashboard backed by GET /api/user/dashboard.
   Displays real DB stats, recent conversations, categories, and articles.
   ========================================================================== */
(() => {
  const { $, esc, fmtDate, toast } = PHC;
  if (!Api.isLoggedIn()) {
    location.replace("login.html?next=dashboard.html");
    return;
  }

  const langSel = $("#dashLang");
  langSel.innerHTML = Object.entries(LANGUAGES).map(([c, l]) => `<option value="${c}">${l.native} (${l.name})</option>`).join("");
  langSel.value = Lang.current;
  langSel.addEventListener("change", async () => {
    try {
      const res = await Api.updateProfile({ language: langSel.value });
      if (res.user) Api.updateUser(res.user);
      toast("Preferred language updated.", "success");
    } catch (err) {
      if (!Api.handleUnauthorized(err)) toast(err.message, "error");
    }
  });

  const kpi = (icon, cls, num, lbl) =>
    `<div class="kpi-card"><div class="icon-tile ${cls}"><i class="fa-solid ${icon}" aria-hidden="true"></i></div>
      <div><div class="kpi-num">${esc(num)}</div><div class="kpi-lbl">${esc(lbl)}</div></div></div>`;

  async function load() {
    try {
      const data = await Api.userDashboard();
      const u = data.user || {};
      const st = data.stats || {};
      if (u.name) Api.updateUser(u);

      $("#dashGreeting").textContent = `Welcome, ${u.name || "Member"}`;
      const contactParts = [u.email, u.phone_number].filter(Boolean).join(" · ");
      $("#dashMeta").textContent = contactParts || "Your personal public health awareness space.";
      if (u.language && LANGUAGES[u.language]) langSel.value = u.language;

      const badges = [];
      if (u.email) {
        badges.push(u.is_email_verified
          ? '<span class="badge green"><i class="fa-solid fa-circle-check"></i> Email Verified</span>'
          : `<a class="badge amber" href="verify.html?channel=email&purpose=verify_email&email=${encodeURIComponent(u.email)}"><i class="fa-solid fa-circle-exclamation"></i> Verify Email</a>`);
      }
      if (u.phone_number) {
        badges.push(u.is_phone_verified
          ? '<span class="badge green"><i class="fa-solid fa-circle-check"></i> Phone Verified</span>'
          : `<a class="badge amber" href="verify.html?channel=phone&purpose=verify_phone&phone=${encodeURIComponent(u.phone_number)}"><i class="fa-solid fa-circle-exclamation"></i> Verify Phone</a>`);
      }
      $("#verifyBadges").innerHTML = badges.join("");

      $("#dashKpis").innerHTML = [
        kpi("fa-comments", "", st.total_conversations ?? 0, "Saved conversations"),
        kpi("fa-circle-question", "cyan", st.total_questions ?? 0, "Questions asked"),
        kpi("fa-virus", "amber", st.total_diseases_available ?? 0, "Diseases in library"),
        kpi("fa-book-open", "green", st.total_articles_available ?? 0, "Health guides"),
      ].join("");

      const chats = data.recent_conversations || [];
      $("#recentChats").innerHTML = chats.length
        ? `<ul class="history-list" style="margin-top:.25rem">${chats.map(c => `
            <li style="display:flex;justify-content:space-between;align-items:center;gap:.75rem;padding:.65rem 0;border-bottom:1px solid var(--border)">
              <div style="min-width:0">
                <strong style="display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(c.title || "Conversation")}</strong>
                <span class="muted" style="font-size:.82rem">${esc(c.message_count || 0)} msgs · ${esc(fmtDate(c.updated_at || c.created_at))}</span>
              </div>
              <a class="btn btn-secondary btn-sm" href="chatbot.html?chat=${encodeURIComponent(c.id)}">Open</a>
            </li>`).join("")}</ul>`
        : `<p class="muted" style="margin:.5rem 0 0">No saved conversations yet. <a href="chatbot.html">Ask your first health question</a>.</p>`;

      const cats = data.categories || [];
      $("#dashCategories").innerHTML = cats.length
        ? cats.map(c => `<a class="chip" href="diseases.html?cat=${encodeURIComponent(c.name)}">${esc(c.name)} <span class="badge blue" style="margin-left:.25rem">${esc(c.count)}</span></a>`).join("")
        : '<span class="muted">No categories available yet.</span>';

      const arts = data.articles || [];
      $("#dashArticles").innerHTML = arts.length
        ? arts.map(a => `<article class="card disease-card">
            <div><p class="sub">${esc(a.category || "Health Guide")}</p><h3>${esc(a.title)}</h3></div>
            <p class="muted" style="font-size:.92rem">${esc((a.content || "").replace(/\*\*/g, "").slice(0, 155))}…</p>
            <a class="btn btn-secondary btn-sm" href="diseases.html?tab=articles">Read guide</a>
          </article>`).join("")
        : '<p class="muted">No health education articles published yet.</p>';
    } catch (err) {
      if (Api.handleUnauthorized(err)) return;
      const box = $("#dashError");
      box.querySelector("span").textContent = err.message;
      box.hidden = false;
    }
  }

  load();
})();
