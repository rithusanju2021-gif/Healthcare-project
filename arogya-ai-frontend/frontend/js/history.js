/* ==========================================================================
   history.js — paginated, searchable private chat history
   (GET /api/history?page=&per_page=&q=, DELETE /api/history/{id}).
   ========================================================================== */
(() => {
  const { $, esc, toast, store, fmtDate, confirmDialog } = PHC;
  const listEl = $("#historyList"), search = $("#historySearch"), state = $("#historyState"), pager = $("#historyPager");
  let items = [], page = 1, perPage = 10, searchTimer = null;

  function showState(icon, html) {
    state.hidden = false;
    pager.hidden = true;
    listEl.innerHTML = "";
    state.innerHTML = `<i class="fa-solid ${icon} big" aria-hidden="true"></i>${html}`;
  }

  async function load(targetPage = page) {
    if (!Api.isLoggedIn()) {
      showState("fa-lock", '<p>Log in to see your saved conversations.</p><a class="btn btn-primary" href="login.html?next=history.html">Log in</a>');
      return;
    }
    page = Math.max(1, targetPage);
    state.hidden = false;
    state.innerHTML = '<div class="spinner"></div><p>Loading conversations…</p>';
    listEl.innerHTML = "";
    pager.hidden = true;
    try {
      const res = await Api.history({ page, per_page: perPage, q: search.value.trim() });
      items = res.history || res.items || [];
      render(res.pagination || null);
    } catch (err) {
      if (Api.handleUnauthorized(err)) return;
      showState("fa-plug-circle-xmark", `<p>${esc(err.message)}</p><button class="btn btn-secondary" id="retry" type="button">Try again</button>`);
      $("#retry").addEventListener("click", () => load(page));
    }
  }

  function render(pg) {
    const q = search.value.trim();
    if (!items.length) {
      showState("fa-comments", q ? "<p>No conversations match your search.</p>" : '<p>No conversations yet.</p><a class="btn btn-primary" href="chatbot.html">Start a chat</a>');
      return;
    }
    state.hidden = true;
    listEl.innerHTML = items.map(i => `<li class="card history-item" data-id="${esc(i.id)}">
      <div class="info"><h3>${esc(i.title || "Untitled conversation")}</h3>${i.preview ? `<p class="preview">${esc(i.preview)}</p>` : ""}
      <span class="when">${esc(i.message_count ?? (i.messages || []).length)} messages · ${fmtDate(i.updated_at || i.created_at)}</span></div>
      <div class="actions"><button class="btn btn-secondary btn-sm" data-act="open" type="button"><i class="fa-regular fa-folder-open" aria-hidden="true"></i> Open</button>
      <button class="btn btn-secondary btn-sm" data-act="delete" type="button" aria-label="Delete ${esc(i.title || "conversation")}"><i class="fa-regular fa-trash-can" aria-hidden="true"></i> Delete</button></div></li>`).join("");

    if (pg && pg.total_pages > 1) {
      pager.hidden = false;
      pager.innerHTML = `
        <button class="btn btn-secondary btn-sm" data-page="${pg.page - 1}" ${pg.has_prev ? "" : "disabled"}>Previous</button>
        <span class="page-info">Page ${pg.page} of ${pg.total_pages} (${pg.total} total)</span>
        <button class="btn btn-secondary btn-sm" data-page="${pg.page + 1}" ${pg.has_next ? "" : "disabled"}>Next</button>`;
    } else {
      pager.hidden = true;
    }
  }

  pager.addEventListener("click", e => {
    const b = e.target.closest("[data-page]");
    if (b && !b.disabled) load(parseInt(b.dataset.page, 10));
  });

  listEl.addEventListener("click", async e => {
    const btn = e.target.closest("[data-act]"); if (!btn) return;
    const li = btn.closest("[data-id]"), item = items.find(i => String(i.id) === li.dataset.id); if (!item) return;
    if (btn.dataset.act === "open") {
      if (Array.isArray(item.messages) && item.messages.length) {
        store.upsert({
          id: String(item.id),
          title: item.title || "Conversation",
          updated: item.updated_at || new Date().toISOString(),
          messages: item.messages.map(m => ({
            role: m.role === "user" ? "user" : "ai",
            text: m.text || m.content || "",
            time: m.time || m.created_at || new Date().toISOString(),
            message_id: m.id || null,
            sources: m.sources || [],
          })),
        });
      }
      location.href = "chatbot.html?chat=" + encodeURIComponent(item.id);
    } else {
      if (!await confirmDialog({ title: "Delete this conversation?", message: `"${item.title || "Untitled conversation"}" will be permanently removed.` })) return;
      try {
        await Api.deleteHistory(item.id);
        store.remove(String(item.id));
        toast("Conversation deleted", "success");
        load(page);
      } catch (err) {
        if (!Api.handleUnauthorized(err)) toast(err.message, "error");
      }
    }
  });

  search.addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => load(1), 280);
  });

  load(1);
})();
