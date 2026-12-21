/* ==========================================================================
   history.js — saved conversations (GET /api/history, DELETE /api/history/{id}).
   ========================================================================== */
(() => {
  const { $, esc, toast, store, fmtDate, confirmDialog } = PHC;
  const listEl = $("#historyList"), search = $("#historySearch"), state = $("#historyState");
  let items = [];

  function showState(icon, html) { state.hidden = false; listEl.innerHTML = ""; state.innerHTML = `<i class="fa-solid ${icon} big" aria-hidden="true"></i>${html}`; }

  async function load() {
    if (!Api.isLoggedIn()) { showState("fa-lock", '<p>Log in to see your saved conversations.</p><a class="btn btn-primary" href="login.html?next=history.html">Log in</a>'); return; }
    state.hidden = false; state.innerHTML = '<div class="spinner"></div><p>Loading conversations…</p>'; listEl.innerHTML = "";
    try {
      const res = await Api.history();
      items = res.history || res.items || [];
      render();
    } catch (err) {
      if (Api.handleUnauthorized(err)) return;
      showState("fa-plug-circle-xmark", `<p>${esc(err.message)}</p><button class="btn btn-secondary" id="retry" type="button">Try again</button>`);
      $("#retry").addEventListener("click", load);
    }
  }

  function render() {
    const q = search.value.trim().toLowerCase();
    const shown = items.filter(i => !q || (i.title || "").toLowerCase().includes(q) || (i.preview || "").toLowerCase().includes(q));
    if (!shown.length) { showState("fa-comments", q ? "<p>No conversations match your search.</p>" : '<p>No conversations yet.</p><a class="btn btn-primary" href="chatbot.html">Start a chat</a>'); return; }
    state.hidden = true;
    listEl.innerHTML = shown.map(i => `<li class="card history-item" data-id="${esc(i.id)}">
      <div class="info"><h3>${esc(i.title || "Untitled conversation")}</h3>${i.preview ? `<p class="preview">${esc(i.preview)}</p>` : ""}
      <span class="when">${fmtDate(i.updated_at || i.created_at)}</span></div>
      <div class="actions"><button class="btn btn-secondary btn-sm" data-act="open" type="button"><i class="fa-regular fa-folder-open" aria-hidden="true"></i> Open</button>
      <button class="btn btn-secondary btn-sm" data-act="delete" type="button" aria-label="Delete ${esc(i.title || "conversation")}"><i class="fa-regular fa-trash-can" aria-hidden="true"></i> Delete</button></div></li>`).join("");
  }

  listEl.addEventListener("click", async e => {
    const btn = e.target.closest("[data-act]"); if (!btn) return;
    const li = btn.closest("[data-id]"), item = items.find(i => String(i.id) === li.dataset.id); if (!item) return;
    if (btn.dataset.act === "open") {
      if (Array.isArray(item.messages) && item.messages.length) {       // make the saved messages available to the chat page
        store.upsert({ id: String(item.id), title: item.title || "Conversation", updated: item.updated_at || new Date().toISOString(),
          messages: item.messages.map(m => ({ role: m.role === "user" ? "user" : "ai", text: m.text || m.content || "", time: m.time || m.created_at || new Date().toISOString() })) });
      }
      location.href = "chatbot.html?chat=" + encodeURIComponent(item.id);
    } else {
      if (!await confirmDialog({ title: "Delete this conversation?", message: `"${item.title || "Untitled conversation"}" will be permanently removed.` })) return;
      try { await Api.deleteHistory(item.id); items = items.filter(i => i !== item); store.remove(String(item.id)); render(); toast("Conversation deleted", "success"); }
      catch (err) { if (!Api.handleUnauthorized(err)) toast(err.message, "error"); }
    }
  });
  search.addEventListener("input", () => items.length && render());
  load();
})();
