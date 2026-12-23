/* ==========================================================================
   chatbot.js — Advanced Healthcare Assistant workspace with:
   - Live SSE streaming (Groq) + JSON fallback
   - Structured clinical consultation cards (Symptom Summary, Possible Conditions,
     Specialist Recommendations, Suggested Tests for Discussion, Follow-up Chips)
   - Emergency banner + Find Nearest Verified Hospitals link
   - Voice input (STT) review-before-send + TTS Pause / Resume / Stop
   - 8-language support (EN/TA/HI/TE/ML/KN/BN/MR) + copy, retry & ratings
   ========================================================================== */
(() => {
  const { $, esc, toast, store, fmtDate, fmtTime, confirmDialog } = PHC;

  const scroller = $("#chatScroll"), inner = $("#chatInner"), welcome = $("#welcome");
  const input = $("#chatInput"), form = $("#chatForm"), sendBtn = $("#sendBtn"), micBtn = $("#micBtn");
  const list = $("#chatList"), sidebar = $("#chatSidebar"), scrim = $("#sidebarScrim");
  const emergencyBox = $("#emergency"), titleEl = $("#chatTitle");

  const EMERGENCY_RE = new RegExp([
    "chest pain", "can'?t breathe", "cannot breathe", "difficulty breathing", "trouble breathing", "shortness of breath", "not breathing",
    "unconscious", "passed out", "fainted", "seizure", "convulsion", "severe bleeding", "bleeding heavily", "vomiting blood", "coughing (up )?blood",
    "blood in (my )?(stool|vomit)", "stroke", "face droop", "slurred speech", "suicid", "ending it all", "want to die", "overdose", "poison", "snake ?bite",
    "நெஞ்சு வலி", "மூச்சு விட", "nenju vali", "moochu vida", "தற்கொலை", "saaga poren",
    "सीने में दर्द", "सांस लेने में", "बेहोश", "seene me dard", "saans lene", "आत्महत्या", "aatmahatya",
    "ఛాతీ నొప్పి", "శ్వాస", "chathi noppi", "oopiri aad", "ఆత్మహత్య",
    "നെഞ്ചുവേദന", "ശ്വാസം മുട്ട", "nenju vedana", "shwasam mutt", "ആത്മഹത്യ",
    "ಎದೆ ನೋವು", "ಉಸಿರಾಟ", "ede novu", "usiraata", "ಆತ್ಮಹತ್ಯೆ",
    "বুকে ব্যথা", "শ্বাসকষ্ট", "buke betha", "আত্মহত্যা",
    "छातीत दुखणे", "श्वास घेण्यास", "आत्महत्या"
  ].join("|"), "i");

  const SUGGESTIONS = [
    "I have a fever.",
    "Find hospitals near me.",
    "Which doctor should I consult?",
    "Explain my symptoms.",
    "Health tips.",
    "What medical test do I need?",
  ];

  let chat = null, busy = false, lastSentSig = "", lastSentAt = 0;
  let speakingWrap = null, speakingText = "";

  const newId = () => "session_" + Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
  const blankChat = () => ({ id: newId(), title: "New chat", updated: new Date().toISOString(), messages: [] });

  function fmt(text) {
    const lines = esc(text || "").split(/\n/);
    let html = "", inList = false;
    for (const raw of lines) {
      let line = raw
        .replace(/^#{1,4}\s+(.*)$/, "<strong>$1</strong>")
        .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
        .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>");
      const m = line.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)/);
      if (m) {
        if (!inList) { html += "<ul>"; inList = true; }
        html += `<li>${m[1]}</li>`;
      } else {
        if (inList) { html += "</ul>"; inList = false; }
        if (line.trim()) html += `<p>${line}</p>`;
      }
    }
    return html + (inList ? "</ul>" : "");
  }

  function sourcesHtml(sources) {
    if (!Array.isArray(sources) || !sources.length) return "";
    const links = sources.map(s => {
      if (typeof s === "string") return `<span class="badge muted">${esc(s)}</span>`;
      const label = esc(s.title || s.name || s.url || "Reference");
      const isMp = s.source_type === "medlineplus";
      const tag = isMp ? "MedlinePlus" : "DB Ref";
      const cls = isMp ? "badge" : "badge blue";
      return s.url
        ? `<a class="${cls}" href="${esc(s.url)}" target="_blank" rel="noopener noreferrer" style="text-decoration:none">${tag}: ${label}</a>`
        : `<span class="${cls}">${label}</span>`;
    }).join(" ");
    return `<div class="sources"><strong style="display:block;margin-bottom:.35rem">Sources &amp; references:</strong><div style="display:flex;flex-wrap:wrap;gap:.35rem">${links}</div></div>`;
  }

  function hospitalRowHtml(h) {
    const isGov = h.facility_type === "government";
    const addr = h.address ? esc(h.address) : "Address unavailable";
    const phone = h.phone
      ? `<a href="tel:${esc(h.phone)}">${esc(h.phone)}</a>`
      : `<span class="muted">Phone unavailable</span>`;
    const dist = h.distance_km !== undefined && h.distance_km !== null ? `${Number(h.distance_km).toFixed(1)} km` : "";
    const emTag = h.emergency_capable === true
      ? `<span class="badge red" style="font-size:.68rem">24x7 Emergency (verified)</span>`
      : (h.emergency_capable === false ? `<span class="badge muted" style="font-size:.68rem">No emergency tag</span>` : "");
    const spec = h.specialties ? `<div class="muted" style="font-size:.78rem">Specialties: ${esc(h.specialties)}</div>` : "";
    const dir = h.directions_url
      ? `<a class="btn btn-secondary btn-sm" style="padding:.24rem .55rem;font-size:.76rem" href="${esc(h.directions_url)}" target="_blank" rel="noopener noreferrer"><i class="fa-solid fa-diamond-turn-right" aria-hidden="true"></i> Directions</a>`
      : "";
    return `<div class="hosp-inline-row">
      <div style="display:flex;justify-content:space-between;gap:.45rem;flex-wrap:wrap;align-items:center">
        <strong>${esc(h.name)}</strong>
        <span style="display:inline-flex;gap:.3rem;align-items:center;flex-wrap:wrap">
          <span class="badge ${isGov ? "green" : "blue"}" style="font-size:.68rem">${isGov ? "Government" : "Private"}</span>
          ${dist ? `<span class="badge muted" style="font-size:.68rem">${esc(dist)}</span>` : ""}
          ${emTag}
        </span>
      </div>
      <div class="muted" style="font-size:.8rem;margin-top:.15rem">${addr}</div>
      ${spec}
      <div style="display:flex;justify-content:space-between;gap:.5rem;align-items:center;flex-wrap:wrap;margin-top:.3rem;font-size:.79rem">
        <span><i class="fa-solid fa-phone" aria-hidden="true"></i> ${phone}</span>
        ${dir}
      </div>
    </div>`;
  }

  function clinicalCardsHtml(m) {
    const blocks = [];
    const sa = m.symptom_analysis;
    if (sa && ((sa.primary_symptoms && sa.primary_symptoms.length) || (sa.negated_symptoms && sa.negated_symptoms.length))) {
      const chips = [];
      (sa.primary_symptoms || []).forEach(x => chips.push(`<span class="badge blue">${esc(x)}</span>`));
      (sa.secondary_symptoms || []).forEach(x => chips.push(`<span class="badge">${esc(x)}</span>`));
      (sa.negated_symptoms || []).forEach(x => chips.push(`<span class="badge muted">No ${esc(x)}</span>`));
      if (sa.duration_text) chips.push(`<span class="badge amber"><i class="fa-regular fa-clock"></i> ${esc(sa.duration_text)}</span>`);
      if (sa.measured_temp) chips.push(`<span class="badge amber">${esc(sa.measured_temp)}</span>`);
      if (sa.severity && sa.severity !== "unspecified") chips.push(`<span class="badge ${sa.severity === "severe" ? "red" : "muted"}">Severity: ${esc(sa.severity)}</span>`);
      if (sa.age_group && sa.age_group !== "unspecified") chips.push(`<span class="badge muted">Age: ${esc(sa.age_group)}</span>`);
      if (sa.urgency_level) chips.push(`<span class="badge ${sa.urgency_level === "urgent" ? "red" : sa.urgency_level === "prompt" ? "amber" : "green"}">Urgency: ${esc(sa.urgency_level)}</span>`);
      blocks.push(`<div class="clinical-card"><h4><i class="fa-solid fa-notes-medical" aria-hidden="true"></i> Symptom Summary</h4><div class="clinical-chips">${chips.join("")}</div></div>`);
    }

    if (Array.isArray(m.expandable_sections) && m.expandable_sections.length) {
      const accs = m.expandable_sections.map(sec => {
        const body = Array.isArray(sec.items) && sec.items.length
          ? `<ul class="expand-list">${sec.items.map(it => `<li>${esc(it)}</li>`).join("")}</ul>`
          : `<p style="margin:.35rem 0 0">${esc(sec.content || "")}</p>`;
        return `<details class="expand-card"><summary>${esc(sec.title || "Read more")}</summary>${body}</details>`;
      }).join("");
      const quickActs = `<div class="expand-actions">
        <button type="button" class="quick-act-btn" data-quick-send="Which doctor should I consult?"><i class="fa-solid fa-user-doctor" aria-hidden="true"></i> Find a doctor</button>
        <button type="button" class="quick-act-btn" data-quick-send="Find hospitals near me."><i class="fa-solid fa-hospital" aria-hidden="true"></i> Nearby hospitals</button>
      </div>`;
      blocks.push(`<div class="expand-group">${accs}${quickActs}</div>`);
    }

    if (Array.isArray(m.follow_up_questions) && m.follow_up_questions.length) {
      const qBtns = m.follow_up_questions.map(q =>
        `<button type="button" class="followup-btn" data-q="${esc(q)}"><i class="fa-solid fa-reply" aria-hidden="true"></i> ${esc(q)}</button>`
      ).join("");
      const skipBtn = sa ? `<button type="button" class="skip-btn" data-act="skip-followup">Skip</button>` : "";
      blocks.push(`<div class="clinical-card"><h4><i class="fa-solid fa-comments" aria-hidden="true"></i> Next Question</h4><div style="display:flex;flex-wrap:wrap;gap:.4rem;align-items:center">${qBtns}${skipBtn}</div></div>`);
    }

    if (Array.isArray(m.possible_conditions) && m.possible_conditions.length) {
      const rows = m.possible_conditions.slice(0, 3).map(c => {
        const pct = Math.round((Number(c.score) || 0) * 100);
        const basePct = c.base_relevance !== undefined ? Math.round((Number(c.base_relevance) || 0) * 100) : null;
        const urgCls = c.urgency_level === "urgent" ? "red" : c.urgency_level === "prompt" ? "amber" : "green";
        const contribHtml = Array.isArray(c.symptom_contributions) && c.symptom_contributions.length
          ? `<details class="explain-drawer"><summary>Why this ranked (Entropy Weights${basePct !== null ? ` · Base overlap: ${basePct}%` : ""})</summary>
              <div class="contrib-list">${c.symptom_contributions.map(ct => {
                const sym = ct.direction === "increases" ? "+" : (ct.direction === "decreases" ? "−" : "·");
                const cls = ct.direction === "increases" ? "green" : (ct.direction === "decreases" ? "red" : "muted");
                return `<span class="badge ${cls}" title="${esc(ct.explanation || "")}">${sym} ${esc(ct.label)} (w=${Number(ct.entropy_weight || 0).toFixed(2)}, ${esc(ct.specificity || "")})</span>`;
              }).join(" ")}</div>
              <div class="muted" style="font-size:.73rem;margin-top:.25rem">Distinctive symptoms carry higher information-entropy weights than common symptoms. Educational ranking only — not a diagnosis.</div>
            </details>`
          : "";
        return `<div class="clinical-item">
          <div style="display:flex;justify-content:space-between;gap:.5rem;flex-wrap:wrap">
            <strong>${esc(c.name)}</strong>
            <span class="badge ${urgCls}">${pct}% relative match</span>
          </div>
          <div class="muted" style="font-size:.82rem;margin-top:.15rem">${esc(c.rationale || "")}</div>
          <div style="font-size:.79rem;margin-top:.2rem">
            <strong style="color:var(--success)">Matched:</strong> ${esc((c.matching_symptoms || []).join(", ") || "—")}
            ${(c.missing_symptoms && c.missing_symptoms.length) ? ` · <strong style="color:var(--muted)">To check:</strong> ${esc(c.missing_symptoms.join(", "))}` : ""}
          </div>
          ${contribHtml}
        </div>`;
      }).join("");
      blocks.push(`<div class="clinical-card"><h4><i class="fa-solid fa-stethoscope" aria-hidden="true"></i> Preliminary Possibilities (Not a Diagnosis)</h4>${rows}</div>`);
    }

    if (Array.isArray(m.doctor_recommendations) && m.doctor_recommendations.length) {
      const rows = m.doctor_recommendations.map(d =>
        `<div class="clinical-item"><strong>${esc(d.specialist)}</strong> — <span class="muted">${esc(d.when_to_consult || d.reason)}</span></div>`
      ).join("");
      blocks.push(`<div class="clinical-card"><h4><i class="fa-solid fa-user-doctor" aria-hidden="true"></i> Recommended Specialist</h4>${rows}</div>`);
    }

    if (Array.isArray(m.recommended_tests) && m.recommended_tests.length) {
      const rows = m.recommended_tests.map(t =>
        `<div class="clinical-item">
          <strong>${esc(t.test_name)}</strong> ${t.requires_evaluation ? '<span class="badge amber" style="font-size:.7rem">Requires doctor evaluation</span>' : ""}
          <div class="muted" style="font-size:.81rem">${esc(t.what_it_checks || "")} ${t.why_considered ? "— " + esc(t.why_considered) : ""}</div>
        </div>`
      ).join("");
      blocks.push(`<div class="clinical-card"><h4><i class="fa-solid fa-vials" aria-hidden="true"></i> Tests a Doctor May Consider</h4>${rows}</div>`);
    }

    if (m.request_location) {
      blocks.push(`<div class="clinical-card" style="display:flex;align-items:center;justify-content:space-between;gap:.65rem;flex-wrap:wrap;background:var(--primary-soft);border-color:#BFDBFE">
        <span><strong>Share location</strong> to list real nearby Government &amp; Private hospitals.</span>
        <div style="display:flex;gap:.4rem;flex-wrap:wrap">
          <button type="button" class="btn btn-primary btn-sm" data-act="share-location" data-query="${esc(m.last_user_query || "Find hospitals near me.")}"><i class="fa-solid fa-location-crosshairs" aria-hidden="true"></i> Share My Location</button>
          <a class="btn btn-secondary btn-sm" href="hospitals.html">Enter City / PIN</a>
        </div>
      </div>`);
    }

    if (m.hospitals && (Array.isArray(m.hospitals.government_hospitals) || Array.isArray(m.hospitals.private_hospitals))) {
      const govList = m.hospitals.government_hospitals || [];
      const pvtList = m.hospitals.private_hospitals || [];
      const ftype = m.hospitals.facility_filter || "all";
      const srcNote = `Source: ${esc(m.hospitals.source || "OpenStreetMap")} · Radius: ${esc(m.hospitals.radius_km || 8)} km · Please verify availability by phone.`;
      let hInner = "";
      if (ftype === "all" || ftype === "government") {
        hInner += `<div class="hosp-group-title"><i class="fa-solid fa-landmark" aria-hidden="true"></i> Government Hospitals (${govList.length})</div>`;
        hInner += govList.length ? govList.slice(0, 5).map(hospitalRowHtml).join("") : `<div class="muted" style="font-size:.82rem;padding:.35rem 0">No government hospitals listed in this map radius.</div>`;
      }
      if (ftype === "all" || ftype === "private") {
        hInner += `<div class="hosp-group-title" style="margin-top:.55rem"><i class="fa-solid fa-hospital" aria-hidden="true"></i> Private Hospitals (${pvtList.length})</div>`;
        hInner += pvtList.length ? pvtList.slice(0, 5).map(hospitalRowHtml).join("") : `<div class="muted" style="font-size:.82rem;padding:.35rem 0">No private hospitals listed in this map radius.</div>`;
      }
      blocks.push(`<div class="clinical-card">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:.5rem;flex-wrap:wrap;margin-bottom:.35rem">
          <h4 style="margin:0"><i class="fa-solid fa-map-location-dot" aria-hidden="true"></i> Real Nearby Hospitals</h4>
          <a class="btn btn-secondary btn-sm" style="padding:.22rem .55rem;font-size:.76rem" href="hospitals.html">Search another location</a>
        </div>
        ${hInner}
        <div class="muted" style="font-size:.74rem;margin-top:.45rem">${srcNote}</div>
      </div>`);
    } else if ((m.show_hospitals || m.emergency) && !m.request_location) {
      blocks.push(`<div class="clinical-card" style="display:flex;align-items:center;justify-content:space-between;gap:.75rem;flex-wrap:wrap;background:${m.emergency ? "var(--error-soft)" : "var(--primary-soft)"};border-color:${m.emergency ? "var(--error-border)" : "#BFDBFE"}">
        <span><strong>${m.emergency ? "Immediate hospital care advised." : "Need in-person medical evaluation?"}</strong> Locate real nearby Government &amp; Private hospitals.</span>
        <a class="btn ${m.emergency ? "btn-danger" : "btn-primary"} btn-sm" href="hospitals.html"><i class="fa-solid fa-hospital" aria-hidden="true"></i> Find Nearby Hospitals</a>
      </div>`);
    }

    return blocks.length ? `<div class="clinical-stack">${blocks.join("")}</div>` : "";
  }

  function engineBadge(m) {
    if (!m.engine || m.engine === "user") return "";
    const labelMap = {
      groq: "Groq AI",
      gemini: "Gemini AI",
      openai: "OpenAI",
      nlp: "Verified Local NLP",
      naive_bayes: "Entropy Naive Bayes",
      hospitals: "Verified Hospital Map",
      safety: "Safety Alert",
    };
    return `<span class="badge muted" style="font-size:.7rem;padding:.08rem .45rem">${esc(labelMap[m.engine] || m.engine)}</span>`;
  }

  function msgHtml(m) {
    const isUser = m.role === "user";
    const rateBtns = isUser ? "" : `<span class="rate-inline" aria-label="Rate this response" data-mid="${esc(m.message_id || "")}">
      ${[1, 2, 3, 4, 5].map(n => `<button type="button" data-act="rate" data-rating="${n}" aria-label="Rate ${n} out of 5">☆</button>`).join("")}
    </span>`;
    return `<div class="msg ${isUser ? "msg-user" : "msg-ai"}">
      <div class="avatar" aria-hidden="true"><i class="fa-solid ${isUser ? "fa-user" : "fa-heart-pulse"}"></i></div>
      <div class="msg-body"><div class="bubble">${isUser ? `<p>${esc(m.text)}</p>` : fmt(m.text)}${isUser ? "" : clinicalCardsHtml(m)}${sourcesHtml(m.sources)}</div>
        <div class="msg-meta"><time datetime="${esc(m.time)}">${fmtTime(m.time)}</time>
        ${engineBadge(m)}
        ${isUser ? "" : `<button type="button" data-act="copy" aria-label="Copy response"><i class="fa-regular fa-copy" aria-hidden="true"></i> Copy</button>
        ${Voice.canSpeak ? `<span class="speak-controls">
          <button type="button" data-act="speak" aria-label="Read response aloud"><i class="fa-solid fa-volume-high" aria-hidden="true"></i> Listen</button>
          <button type="button" data-act="pause-speak" aria-label="Pause or resume" hidden><i class="fa-solid fa-pause" aria-hidden="true"></i> Pause</button>
          <button type="button" data-act="stop-speak" aria-label="Stop reading" hidden><i class="fa-solid fa-stop" aria-hidden="true"></i> Stop</button>
        </span>` : ""}
        ${rateBtns}`}
        </div></div></div>`;
  }

  function appendMsg(m) {
    inner.insertAdjacentHTML("beforeend", msgHtml(m));
    const el = inner.lastElementChild;
    el._text = m.text;
    scroller.scrollTop = scroller.scrollHeight;
    return el;
  }

  function renderChat() {
    inner.innerHTML = "";
    welcome.hidden = chat.messages.length > 0;
    chat.messages.forEach(appendMsg);
    titleEl.textContent = chat.messages.length ? chat.title : "AI Chatbot";
    scroller.scrollTop = scroller.scrollHeight;
  }

  function renderSidebar() {
    const chats = store.all().sort((a, b) => new Date(b.updated) - new Date(a.updated));
    list.innerHTML = chats.length ? chats.map(c => `<li class="chat-list-item${c.id === chat.id ? " active" : ""}" data-id="${esc(c.id)}">
        <button class="open-chat" type="button"><span class="title">${esc(c.title)}</span><span class="when">${fmtDate(c.updated)}</span></button>
        <button class="del-chat" type="button" aria-label="Delete conversation ${esc(c.title)}"><i class="fa-regular fa-trash-can" aria-hidden="true"></i></button></li>`).join("")
      : `<li class="muted" style="padding:.75rem;font-size:.9rem">No conversations yet. Ask your first question.</li>`;
  }
  const persist = () => { chat.updated = new Date().toISOString(); store.upsert(chat); renderSidebar(); };

  function openChat(c) { stopAll(); chat = c; hideEmergency(); renderChat(); renderSidebar(); closeSidebar(); }
  function startNew() { stopAll(); openChat(blankChat()); input.focus(); }

  function createStreamingRow() {
    inner.insertAdjacentHTML("beforeend", `<div class="msg msg-ai" id="streamRow"><div class="avatar" aria-hidden="true"><i class="fa-solid fa-heart-pulse"></i></div>
      <div class="msg-body"><div class="bubble" id="streamBubble"><span class="typing" role="status" aria-label="Assistant is thinking"><span></span><span></span><span></span></span></div></div></div>`);
    scroller.scrollTop = scroller.scrollHeight;
    return $("#streamRow");
  }
  const removeStreamRow = () => { const r = $("#streamRow"); r && r.remove(); };

  function showEmergency() { emergencyBox.hidden = false; emergencyBox.querySelector("span").textContent = Lang.t("emergency"); }
  function hideEmergency() { emergencyBox.hidden = true; }

  function showError(err, text) {
    const unauth = err.kind === "unauthorized";
    inner.insertAdjacentHTML("beforeend", `<div class="msg msg-ai msg-error" id="errorRow"><div class="avatar" aria-hidden="true"><i class="fa-solid fa-triangle-exclamation"></i></div>
      <div class="msg-body"><div class="bubble" role="alert"><p><strong>${err.kind === "network" ? "Connection error" : "The assistant could not answer"}</strong></p><p>${esc(err.message)}</p></div>
      <div class="msg-meta">${unauth ? '<a href="login.html?next=chatbot.html">Log in</a>' : '<button type="button" data-act="retry"><i class="fa-solid fa-rotate-right" aria-hidden="true"></i> Try again</button>'}</div></div></div>`);
    $("#errorRow").dataset.text = text;
    scroller.scrollTop = scroller.scrollHeight;
  }

  async function send(raw, coords = null) {
    const text = (raw || "").trim();
    if (!text || busy) return;

    const sig = `${chat.id}|${text}|${coords ? `${coords.lat},${coords.lon}` : ""}`;
    const now = Date.now();
    if (sig === lastSentSig && (now - lastSentAt) < 1500) return;
    lastSentSig = sig;
    lastSentAt = now;

    busy = true;
    sendBtn.disabled = true;
    $("#errorRow") && $("#errorRow").remove();
    hideEmergency();
    if (EMERGENCY_RE.test(text)) showEmergency();
    welcome.hidden = true;

    const userMsg = { role: "user", text, time: new Date().toISOString() };
    chat.messages.push(userMsg);
    if (chat.messages.length === 1) chat.title = text.length > 42 ? text.slice(0, 42) + "…" : text;
    persist();
    appendMsg(userMsg);
    titleEl.textContent = chat.title;
    input.value = "";
    autosize();

    createStreamingRow();
    const streamBubble = $("#streamBubble");
    let streamedText = "";
    let finalRes = null;
    const payload = { message: text, language: Lang.current, session_id: chat.id };
    if (coords && Number.isFinite(coords.lat) && Number.isFinite(coords.lon)) {
      payload.lat = coords.lat;
      payload.lon = coords.lon;
    }

    try {
      finalRes = await Api.chatStream(payload, {
        onMeta: meta => { if (meta && meta.emergency) showEmergency(); },
        onDelta: chunk => {
          if (!chunk) return;
          streamedText += chunk;
          streamBubble.innerHTML = fmt(streamedText);
          scroller.scrollTop = scroller.scrollHeight;
        },
      });
    } catch (streamErr) {
      if (!streamedText && streamErr.kind !== "unauthorized" && streamErr.status !== 403 && streamErr.status !== 400) {
        try {
          finalRes = await Api.chat(payload);
        } catch (err2) {
          removeStreamRow();
          showError(err2, text);
          busy = false;
          sendBtn.disabled = false;
          input.focus();
          return;
        }
      } else {
        removeStreamRow();
        showError(streamErr, text);
        busy = false;
        sendBtn.disabled = false;
        input.focus();
        return;
      }
    }

    removeStreamRow();
    if (!finalRes || typeof finalRes.reply !== "string" || !finalRes.reply.trim()) {
      showError(new Api.ApiError("The server returned an empty reply."), text);
    } else {
      const aiMsg = {
        role: "ai",
        text: finalRes.reply,
        time: new Date().toISOString(),
        message_id: finalRes.message_id || null,
        engine: finalRes.engine || "nlp",
        emergency: !!finalRes.emergency,
        sources: Array.isArray(finalRes.sources) ? finalRes.sources : [],
        symptom_analysis: finalRes.symptom_analysis || null,
        follow_up_questions: Array.isArray(finalRes.follow_up_questions) ? finalRes.follow_up_questions : [],
        possible_conditions: Array.isArray(finalRes.possible_conditions) ? finalRes.possible_conditions : [],
        doctor_recommendations: Array.isArray(finalRes.doctor_recommendations) ? finalRes.doctor_recommendations : [],
        recommended_tests: Array.isArray(finalRes.recommended_tests) ? finalRes.recommended_tests : [],
        expandable_sections: Array.isArray(finalRes.expandable_sections) ? finalRes.expandable_sections : [],
        hospitals: finalRes.hospitals || null,
        request_location: !!finalRes.request_location,
        last_user_query: text,
        show_hospitals: !!finalRes.show_hospitals,
      };
      chat.messages.push(aiMsg);
      persist();
      appendMsg(aiMsg);
      if (finalRes.emergency) showEmergency();
    }

    busy = false;
    sendBtn.disabled = false;
    input.focus();
  }

  /* ---------- Voice controls (STT review-before-send + TTS pause/resume/stop) ---------- */
  function resetSpeakControls() {
    if (speakingWrap) {
      const listenB = speakingWrap.querySelector('[data-act="speak"]');
      const pauseB = speakingWrap.querySelector('[data-act="pause-speak"]');
      const stopB = speakingWrap.querySelector('[data-act="stop-speak"]');
      if (listenB) listenB.hidden = false;
      if (pauseB) { pauseB.hidden = true; pauseB.innerHTML = '<i class="fa-solid fa-pause" aria-hidden="true"></i> Pause'; }
      if (stopB) stopB.hidden = true;
      speakingWrap = null;
      speakingText = "";
    }
  }
  function stopAll() { Voice.stop(); Voice.stopSpeaking(); setMic(false); resetSpeakControls(); }
  function setMic(on) {
    micBtn.classList.toggle("recording", on); micBtn.setAttribute("aria-pressed", on);
    micBtn.setAttribute("aria-label", on ? "Stop recording" : "Start voice input");
    micBtn.firstElementChild.className = on ? "fa-solid fa-stop" : "fa-solid fa-microphone";
  }

  micBtn.addEventListener("click", () => {
    if (Voice.listening) { Voice.stop(); return; }
    if (!Voice.canListen) { toast("Voice input is not supported in this browser. Please type your question.", "error"); return; }
    Voice.stopSpeaking(); resetSpeakControls();
    const base = input.value ? input.value.trim() + " " : "";
    setMic(true);
    toast("Listening… review recognized text before sending.", "info");
    Voice.start(Lang.speechCode(), {
      onText: text => { input.value = base + text; autosize(); },
      onEnd: () => { setMic(false); input.focus(); },
      onError: msg => toast(msg, "error")
    });
  });

  function autosize() { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight, 140) + "px"; }
  input.addEventListener("input", autosize);
  input.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } });
  form.addEventListener("submit", e => { e.preventDefault(); Voice.stop(); send(input.value); });

  scroller.addEventListener("click", async e => {
    const quickSend = e.target.closest("[data-quick-send]");
    if (quickSend) {
      send(quickSend.dataset.quickSend);
      return;
    }
    const sug = e.target.closest("[data-q]");
    if (sug) {
      if (sug.classList.contains("followup-btn")) {
        input.value = "";
        toast("Reply to this question in the box below (or tap Skip).", "info");
        input.focus();
      } else {
        send(sug.dataset.q);
      }
      return;
    }
    const btn = e.target.closest("[data-act]"); if (!btn) return;
    const row = btn.closest(".msg");
    if (btn.dataset.act === "skip-followup") {
      send("skip");
      return;
    }
    if (btn.dataset.act === "share-location") {
      if (!navigator.geolocation) {
        toast("Location access is not supported in this browser. Type your city or PIN code instead.", "error");
        return;
      }
      const q = btn.dataset.query || "Find hospitals near me.";
      btn.disabled = true;
      btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin" aria-hidden="true"></i> Locating…';
      navigator.geolocation.getCurrentPosition(
        pos => {
          send(q, { lat: pos.coords.latitude, lon: pos.coords.longitude });
        },
        () => {
          btn.disabled = false;
          btn.innerHTML = '<i class="fa-solid fa-location-crosshairs" aria-hidden="true"></i> Share My Location';
          toast("Location permission denied. Type a city or PIN code (e.g. 'hospitals in Coimbatore').", "info");
          input.focus();
        },
        { enableHighAccuracy: true, timeout: 10000 }
      );
      return;
    }
    if (btn.dataset.act === "retry") {
      const errEl = btn.closest("#errorRow");
      const t = errEl.dataset.text;
      errEl.remove();
      if (chat.messages.length && chat.messages[chat.messages.length - 1].role === "user") {
        chat.messages.pop();
        persist();
        inner.lastElementChild && inner.lastElementChild.remove();
      }
      send(t);
    }
    if (btn.dataset.act === "copy") {
      try { await navigator.clipboard.writeText(row._text); toast("Response copied", "success"); }
      catch { toast("Copy failed. Select the text and copy it manually.", "error"); }
    }
    if (btn.dataset.act === "speak") {
      const wrap = btn.closest(".speak-controls");
      Voice.stopSpeaking();
      resetSpeakControls();
      speakingWrap = wrap;
      speakingText = row._text;
      const pauseB = wrap.querySelector('[data-act="pause-speak"]');
      const stopB = wrap.querySelector('[data-act="stop-speak"]');
      btn.hidden = true;
      pauseB.hidden = false;
      stopB.hidden = false;
      if (!Voice.speak(speakingText, Lang.speechCode(), resetSpeakControls)) {
        resetSpeakControls();
        toast("Read-aloud is not supported for this language in your browser.", "error");
      }
    }
    if (btn.dataset.act === "pause-speak") {
      if (Voice.paused) {
        Voice.resumeSpeaking();
        btn.innerHTML = '<i class="fa-solid fa-pause" aria-hidden="true"></i> Pause';
      } else {
        Voice.pauseSpeaking();
        btn.innerHTML = '<i class="fa-solid fa-play" aria-hidden="true"></i> Resume';
      }
    }
    if (btn.dataset.act === "stop-speak") {
      Voice.stopSpeaking();
      resetSpeakControls();
    }
    if (btn.dataset.act === "rate") {
      const wrap = btn.closest(".rate-inline");
      const rating = parseInt(btn.dataset.rating, 10);
      const mid = wrap.dataset.mid ? parseInt(wrap.dataset.mid, 10) : undefined;
      try {
        await Api.feedback({ rating, session_id: chat.id, message_id: mid, language: Lang.current });
        wrap.innerHTML = `<span class="muted" style="font-size:.8rem">Rated ${rating}★</span>`;
        toast("Thanks for rating this answer!", "success");
      } catch (err) { toast(err.message || "Could not submit feedback.", "error"); }
    }
  });

  list.addEventListener("click", async e => {
    const li = e.target.closest(".chat-list-item"); if (!li) return;
    const c = store.get(li.dataset.id); if (!c) return;
    if (e.target.closest(".del-chat")) {
      if (!await confirmDialog({ title: "Delete this conversation?", message: `"${c.title}" will be removed from this device${Api.isLoggedIn() ? " and your account" : ""}.` })) return;
      if (Api.isLoggedIn()) { try { await Api.deleteHistory(c.id); } catch { /* ignore */ } }
      store.remove(c.id);
      if (c.id === chat.id) startNew(); else renderSidebar();
      toast("Conversation deleted", "success");
    } else openChat(c);
  });

  $("#newChatBtn").addEventListener("click", startNew);
  $("#clearBtn").addEventListener("click", async () => {
    if (!chat.messages.length) { toast("This conversation is already empty."); return; }
    if (!await confirmDialog({ title: "Clear this conversation?", message: "All messages in this chat will be removed from this device.", confirmText: "Clear" })) return;
    stopAll();
    if (Api.isLoggedIn()) { try { await Api.deleteHistory(chat.id); } catch { /* ignore */ } }
    chat.messages = []; chat.title = "New chat"; store.remove(chat.id); hideEmergency(); renderChat(); renderSidebar();
  });

  const openSidebar = () => { sidebar.classList.add("open"); scrim.hidden = false; };
  function closeSidebar() { sidebar.classList.remove("open"); scrim.hidden = true; }
  $("#sidebarToggle").addEventListener("click", openSidebar);
  scrim.addEventListener("click", closeSidebar);
  document.addEventListener("keydown", e => { if (e.key === "Escape") closeSidebar(); });
  document.addEventListener("langchange", () => { if (!emergencyBox.hidden) showEmergency(); stopAll(); });
  document.addEventListener("apistatus", e => { $("#offlineNote").hidden = e.detail.online; });

  $("#suggestGrid").innerHTML = SUGGESTIONS.map(q => `<button type="button" class="suggest-card" data-q="${esc(q)}"><i class="fa-solid fa-circle-question" aria-hidden="true"></i><span>${esc(q)}</span></button>`).join("");
  const params = new URLSearchParams(location.search);
  chat = (params.get("chat") && store.get(params.get("chat"))) || blankChat();
  renderChat();
  renderSidebar();
  if (params.get("q")) { input.value = params.get("q"); autosize(); }
  if (!Voice.canListen) { micBtn.title = "Voice input is not supported in this browser"; }
})();
