/* ==========================================================================
   chatbot.js — Premium chat workspace with live SSE streaming (Groq),
   fallback to POST /api/chat, MedlinePlus + WHO/MoHFW source badges,
   duplicate-submission protection, retry, voice, copy, ratings & history.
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
    "blood in (my )?(stool|vomit)", "stroke", "face droop", "slurred speech", "suicid", "overdose", "poison", "snake ?bite", "severe (abdominal|stomach) pain",
    "நெஞ்சு வலி", "மூச்சு விட", "சுயநினைவ", "सीने में दर्द", "सांस लेने में", "बेहोश", "ఛాతీ నొప్పి", "శ్వాస", "നെഞ്ചുവേദന", "ശ്വാസം മുട്ട", "ಎದೆ ನೋವು", "ಉಸಿರಾಟ"
  ].join("|"), "i");

  const SUGGESTIONS = [
    "What are the symptoms and warning signs of dengue?",
    "How can I manage diabetes risk through lifestyle?",
    "What is the difference between malaria and dengue?",
    "Share balanced nutrition and daily hygiene tips",
    "How can I support my mental wellness naturally?",
    "Why is childhood vaccination important?",
  ];

  let chat = null, busy = false, lastSentSig = "", lastSentAt = 0, speakingBtn = null;

  const newId = () => "session_" + Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
  const blankChat = () => ({ id: newId(), title: "New chat", updated: new Date().toISOString(), messages: [] });

  /* ---------- Safe markdown formatter: **bold**, *italic*, headings, lists ---------- */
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

  function engineBadge(m) {
    if (!m.engine || m.engine === "user") return "";
    const labelMap = { groq: "Groq AI", gemini: "Gemini AI", openai: "OpenAI", nlp: "Verified Local NLP", safety: "Safety Alert" };
    return `<span class="badge muted" style="font-size:.7rem;padding:.08rem .45rem">${esc(labelMap[m.engine] || m.engine)}</span>`;
  }

  /* ---------- Rendering ---------- */
  function msgHtml(m) {
    const isUser = m.role === "user";
    const rateBtns = isUser ? "" : `<span class="rate-inline" aria-label="Rate this response" data-mid="${esc(m.message_id || "")}">
      ${[1, 2, 3, 4, 5].map(n => `<button type="button" data-act="rate" data-rating="${n}" aria-label="Rate ${n} out of 5">☆</button>`).join("")}
    </span>`;
    return `<div class="msg ${isUser ? "msg-user" : "msg-ai"}">
      <div class="avatar" aria-hidden="true"><i class="fa-solid ${isUser ? "fa-user" : "fa-heart-pulse"}"></i></div>
      <div class="msg-body"><div class="bubble">${isUser ? `<p>${esc(m.text)}</p>` : fmt(m.text)}${sourcesHtml(m.sources)}</div>
        <div class="msg-meta"><time datetime="${esc(m.time)}">${fmtTime(m.time)}</time>
        ${engineBadge(m)}
        ${isUser ? "" : `<button type="button" data-act="copy" aria-label="Copy response"><i class="fa-regular fa-copy" aria-hidden="true"></i> Copy</button>
        ${Voice.canSpeak ? `<button type="button" data-act="speak" aria-label="Read response aloud"><i class="fa-solid fa-volume-high" aria-hidden="true"></i> Listen</button>` : ""}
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

  /* ---------- Conversation actions ---------- */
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

  async function send(raw) {
    const text = (raw || "").trim();
    if (!text || busy) return;

    // Duplicate-submission protection within 1.5s window
    const sig = `${chat.id}|${text}`;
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

    const streamRow = createStreamingRow();
    const streamBubble = $("#streamBubble");
    let streamedText = "";
    let finalRes = null;

    const payload = { message: text, language: Lang.current, session_id: chat.id };

    try {
      finalRes = await Api.chatStream(payload, {
        onMeta: meta => {
          if (meta && meta.emergency) showEmergency();
        },
        onDelta: chunk => {
          if (!chunk) return;
          streamedText += chunk;
          streamBubble.innerHTML = fmt(streamedText);
          scroller.scrollTop = scroller.scrollHeight;
        },
      });
    } catch (streamErr) {
      // Fallback cleanly to standard JSON /api/chat if SSE is blocked by a proxy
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
        sources: Array.isArray(finalRes.sources) ? finalRes.sources : [],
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

  /* ---------- Voice ---------- */
  function stopAll() { Voice.stop(); Voice.stopSpeaking(); setMic(false); resetSpeakBtn(); }
  function setMic(on) {
    micBtn.classList.toggle("recording", on); micBtn.setAttribute("aria-pressed", on);
    micBtn.setAttribute("aria-label", on ? "Stop recording" : "Start voice input");
    micBtn.firstElementChild.className = on ? "fa-solid fa-stop" : "fa-solid fa-microphone";
  }
  function resetSpeakBtn() {
    if (speakingBtn) { speakingBtn.innerHTML = '<i class="fa-solid fa-volume-high" aria-hidden="true"></i> Listen'; speakingBtn.setAttribute("aria-label", "Read response aloud"); speakingBtn = null; }
  }
  micBtn.addEventListener("click", () => {
    if (Voice.listening) { Voice.stop(); return; }
    if (!Voice.canListen) { toast("Voice input is not supported in this browser. Please type your question.", "error"); return; }
    Voice.stopSpeaking(); resetSpeakBtn();
    const base = input.value ? input.value.trim() + " " : "";
    setMic(true);
    Voice.start(Lang.speechCode(), {
      onText: text => { input.value = base + text; autosize(); },
      onEnd: () => { setMic(false); input.focus(); },
      onError: msg => toast(msg, "error")
    });
  });

  /* ---------- Event wiring ---------- */
  function autosize() { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight, 140) + "px"; }
  input.addEventListener("input", autosize);
  input.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } });
  form.addEventListener("submit", e => { e.preventDefault(); Voice.stop(); send(input.value); });

  scroller.addEventListener("click", async e => {
    const sug = e.target.closest("[data-q]");
    if (sug) { send(sug.dataset.q); return; }
    const btn = e.target.closest("[data-act]"); if (!btn) return;
    const row = btn.closest(".msg");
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
      const wasThis = speakingBtn === btn; Voice.stopSpeaking(); resetSpeakBtn();
      if (wasThis) return;
      speakingBtn = btn; btn.innerHTML = '<i class="fa-solid fa-stop" aria-hidden="true"></i> Stop'; btn.setAttribute("aria-label", "Stop reading aloud");
      if (!Voice.speak(row._text, Lang.speechCode(), resetSpeakBtn)) { resetSpeakBtn(); toast("Read-aloud is not supported in this browser.", "error"); }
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
      if (Api.isLoggedIn()) { try { await Api.deleteHistory(c.id); } catch { /* ignore if device-only */ } }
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
    if (Api.isLoggedIn()) { try { await Api.deleteHistory(chat.id); } catch { /* ignore if device-only */ } }
    chat.messages = []; chat.title = "New chat"; store.remove(chat.id); hideEmergency(); renderChat(); renderSidebar();
  });

  const openSidebar = () => { sidebar.classList.add("open"); scrim.hidden = false; };
  function closeSidebar() { sidebar.classList.remove("open"); scrim.hidden = true; }
  $("#sidebarToggle").addEventListener("click", openSidebar);
  scrim.addEventListener("click", closeSidebar);
  document.addEventListener("keydown", e => { if (e.key === "Escape") closeSidebar(); });
  document.addEventListener("langchange", () => { if (!emergencyBox.hidden) showEmergency(); stopAll(); });
  document.addEventListener("apistatus", e => { $("#offlineNote").hidden = e.detail.online; });

  /* ---------- Init ---------- */
  $("#suggestGrid").innerHTML = SUGGESTIONS.map(q => `<button type="button" class="suggest-card" data-q="${esc(q)}"><i class="fa-solid fa-circle-question" aria-hidden="true"></i><span>${esc(q)}</span></button>`).join("");
  const params = new URLSearchParams(location.search);
  chat = (params.get("chat") && store.get(params.get("chat"))) || blankChat();
  renderChat();
  renderSidebar();
  if (params.get("q")) { input.value = params.get("q"); autosize(); }
  if (!Voice.canListen) { micBtn.title = "Voice input is not supported in this browser"; }
})();
