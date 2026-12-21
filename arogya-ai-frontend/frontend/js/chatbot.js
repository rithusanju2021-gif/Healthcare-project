/* ==========================================================================
   chatbot.js — chat workspace: conversations, sending, voice, copy, emergency notice.
   Answers always come from POST /api/chat. If the call fails, an error is shown;
   no answer is ever fabricated on the client.
   ========================================================================== */
(() => {
  const { $, esc, toast, store, fmtDate, fmtTime, confirmDialog } = PHC;

  const scroller = $("#chatScroll"), inner = $("#chatInner"), welcome = $("#welcome");
  const input = $("#chatInput"), form = $("#chatForm"), sendBtn = $("#sendBtn"), micBtn = $("#micBtn");
  const list = $("#chatList"), sidebar = $("#chatSidebar"), scrim = $("#sidebarScrim");
  const emergencyBox = $("#emergency"), titleEl = $("#chatTitle");

  /* Phrases (several languages) that trigger the emergency notice before any answer arrives */
  const EMERGENCY_RE = new RegExp([
    "chest pain", "can'?t breathe", "cannot breathe", "difficulty breathing", "trouble breathing", "shortness of breath", "not breathing",
    "unconscious", "passed out", "fainted", "seizure", "convulsion", "severe bleeding", "bleeding heavily", "vomiting blood", "coughing (up )?blood",
    "blood in (my )?(stool|vomit)", "stroke", "face droop", "slurred speech", "suicid", "overdose", "poison", "snake ?bite", "severe (abdominal|stomach) pain",
    "நெஞ்சு வலி", "மூச்சு விட", "சுயநினைவ", "सीने में दर्द", "सांस लेने में", "बेहोश", "ఛాతీ నొప్పి", "శ్వాస", "നെഞ്ചുവേദന", "ശ്വാസം മുട്ട", "ಎದೆ ನೋವು", "ಉಸಿರಾಟ"
  ].join("|"), "i");

  const SUGGESTIONS = ["What is dengue?", "How can I prevent malaria?", "What are the symptoms of diabetes?", "How can I prevent mosquito breeding?", "What are the warning signs of dehydration?"];

  let chat = null, busy = false, lastUserText = "", speakingBtn = null;

  const newId = () => "session_" + Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
  const blankChat = () => ({ id: newId(), title: "New chat", updated: new Date().toISOString(), messages: [] });

  /* ---------- Safe, minimal formatting for replies: **bold**, "- " lists, line breaks ---------- */
  function fmt(text) {
    const lines = esc(text).split(/\n/); let html = "", inList = false;
    for (const raw of lines) {
      const line = raw.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
      const m = line.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)/);
      if (m) { if (!inList) { html += "<ul>"; inList = true; } html += `<li>${m[1]}</li>`; }
      else { if (inList) { html += "</ul>"; inList = false; } if (line.trim()) html += `<p>${line}</p>`; }
    }
    return html + (inList ? "</ul>" : "");
  }

  /* ---------- Rendering ---------- */
  function msgHtml(m) {
    const isUser = m.role === "user";
    const sources = (m.sources || []).length
      ? `<div class="sources"><strong>Sources:</strong> ${m.sources.map(s => typeof s === "string" ? esc(s)
          : (s.url ? `<a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.title || s.url)}</a>` : esc(s.title || s.name || ""))).join(", ")}</div>` : "";
    const rateBtns = isUser ? "" : `<span class="rate-inline" aria-label="Rate this response" data-mid="${esc(m.message_id || "")}">
      ${[1, 2, 3, 4, 5].map(n => `<button type="button" data-act="rate" data-rating="${n}" aria-label="Rate ${n} out of 5" style="padding:0 3px;font-size:.82rem">☆</button>`).join("")}
    </span>`;
    return `<div class="msg ${isUser ? "msg-user" : "msg-ai"}">
      <div class="avatar" aria-hidden="true"><i class="fa-solid ${isUser ? "fa-user" : "fa-heart-pulse"}"></i></div>
      <div class="msg-body"><div class="bubble">${isUser ? `<p>${esc(m.text)}</p>` : fmt(m.text)}${sources}</div>
        <div class="msg-meta"><time datetime="${esc(m.time)}">${fmtTime(m.time)}</time>
        ${isUser ? "" : `<button type="button" data-act="copy" aria-label="Copy response"><i class="fa-regular fa-copy" aria-hidden="true"></i> Copy</button>
        ${Voice.canSpeak ? `<button type="button" data-act="speak" aria-label="Read response aloud"><i class="fa-solid fa-volume-high" aria-hidden="true"></i> Listen</button>` : ""}
        ${rateBtns}`}
        </div></div></div>`;
  }
  function appendMsg(m) {
    inner.insertAdjacentHTML("beforeend", msgHtml(m));
    const el = inner.lastElementChild; el._text = m.text;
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

  function showTyping() {
    inner.insertAdjacentHTML("beforeend", `<div class="msg msg-ai" id="typingRow"><div class="avatar" aria-hidden="true"><i class="fa-solid fa-heart-pulse"></i></div>
      <div class="msg-body"><div class="bubble"><span class="typing" role="status" aria-label="Assistant is typing"><span></span><span></span><span></span></span></div></div></div>`);
    scroller.scrollTop = scroller.scrollHeight;
  }
  const hideTyping = () => { const t = $("#typingRow"); t && t.remove(); };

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
    busy = true; sendBtn.disabled = true; lastUserText = text;
    $("#errorRow") && $("#errorRow").remove();
    hideEmergency(); if (EMERGENCY_RE.test(text)) showEmergency();
    welcome.hidden = true;

    const userMsg = { role: "user", text, time: new Date().toISOString() };
    chat.messages.push(userMsg);
    if (chat.messages.length === 1) chat.title = text.length > 42 ? text.slice(0, 42) + "…" : text;
    persist(); appendMsg(userMsg); titleEl.textContent = chat.title;
    input.value = ""; autosize(); showTyping();

    try {
      const res = await Api.chat({ message: text, language: Lang.current, session_id: chat.id });
      if (typeof res.reply !== "string" || !res.reply.trim()) throw new Api.ApiError("The server returned an empty reply.");
      hideTyping();
      const aiMsg = { role: "ai", text: res.reply, time: new Date().toISOString(), message_id: res.message_id || null, sources: Array.isArray(res.sources) ? res.sources : [] };
      chat.messages.push(aiMsg); persist(); appendMsg(aiMsg);
      if (res.emergency) showEmergency();
    } catch (err) {
      hideTyping(); showError(err, text);
    } finally {
      busy = false; sendBtn.disabled = false; input.focus();
    }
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
    if (btn.dataset.act === "retry") { const t = btn.closest("#errorRow").dataset.text; $("#errorRow").remove(); chat.messages.pop(); persist(); inner.lastElementChild && inner.lastElementChild.remove(); send(t); }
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
      if (!await confirmDialog({ title: "Delete this conversation?", message: `"${c.title}" will be removed from this device.` })) return;
      store.remove(c.id); if (c.id === chat.id) startNew(); else renderSidebar();
      toast("Conversation deleted", "success");
    } else openChat(c);
  });

  $("#newChatBtn").addEventListener("click", startNew);
  $("#clearBtn").addEventListener("click", async () => {
    if (!chat.messages.length) { toast("This conversation is already empty."); return; }
    if (!await confirmDialog({ title: "Clear this conversation?", message: "All messages in this chat will be removed from this device.", confirmText: "Clear" })) return;
    stopAll(); chat.messages = []; chat.title = "New chat"; store.remove(chat.id); hideEmergency(); renderChat(); renderSidebar();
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
  renderChat(); renderSidebar();
  if (params.get("q")) { input.value = params.get("q"); autosize(); }
  if (!Voice.canListen) { micBtn.title = "Voice input is not supported in this browser"; }
})();
