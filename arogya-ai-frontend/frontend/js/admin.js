/* ==========================================================================
   admin.js — role-protected admin dashboard. Generic CRUD over /api/admin/<resource>.
   The backend must enforce the admin role; this page only hides the UI from others.
   ========================================================================== */
(() => {
  const { $, $$, esc, toast, openModal, closeModal, confirmDialog } = PHC;

  /* Resource definitions drive the table columns and the add/edit form. */
  const RESOURCES = {
    diseases: { label: "Disease", plural: "Diseases", icon: "fa-virus", id: "id", cols: ["name", "category", "description"],
      fields: [{ k: "name", l: "Name", req: 1 }, { k: "category", l: "Category", req: 1 }, { k: "description", l: "Short description", t: "textarea", req: 1 },
               { k: "symptoms", l: "Symptoms (one per line)", t: "lines" }, { k: "prevention", l: "Prevention (one per line)", t: "lines" }] },
    faqs: { label: "FAQ", plural: "FAQs", icon: "fa-circle-question", id: "id", cols: ["question", "language"],
      fields: [{ k: "question", l: "Question", req: 1 }, { k: "answer", l: "Answer", t: "textarea", req: 1 }, { k: "language", l: "Language", t: "lang" }] },
    "health-info": { label: "Health information", plural: "Health information", icon: "fa-notes-medical", id: "id", cols: ["title", "category", "content"],
      fields: [{ k: "title", l: "Title", req: 1 }, { k: "category", l: "Category" }, { k: "content", l: "Content", t: "textarea", req: 1 }] },
    sources: { label: "Source", plural: "Sources", icon: "fa-book-medical", id: "id", cols: ["name", "url", "description"],
      fields: [{ k: "name", l: "Source name", req: 1 }, { k: "url", l: "Web address (https://…)", t: "url", req: 1 }, { k: "description", l: "Description", t: "textarea" }] },
    languages: { label: "Language", plural: "Languages", icon: "fa-language", id: "id", cols: ["code", "name", "enabled"],
      fields: [{ k: "code", l: "Language code (e.g. ta)", req: 1 }, { k: "name", l: "Language name", req: 1 }, { k: "enabled", l: "Enabled", t: "check" }] }
  };

  const view = $("#adminView");
  if (!Api.isLoggedIn()) { location.replace("login.html?next=admin.html"); return; }
  if (!Api.isAdmin()) {
    $("#adminApp").hidden = true; $("#denied").hidden = false; return;
  }

  let tab = "overview", rows = [], editing = null;

  /* ---------- Tabs ---------- */
  const tabsEl = $("#adminTabs");
  tabsEl.innerHTML = [["overview", "Overview"], ...Object.entries(RESOURCES).map(([k, r]) => [k, r.plural])]
    .map(([k, l]) => `<button class="tab" role="tab" type="button" data-tab="${k}" aria-selected="${k === tab}">${esc(l)}</button>`).join("");
  tabsEl.addEventListener("click", e => { const b = e.target.closest("[data-tab]"); if (b) select(b.dataset.tab); });
  tabsEl.addEventListener("keydown", e => {
    if (!["ArrowRight", "ArrowLeft"].includes(e.key)) return;
    const t = $$(".tab", tabsEl), i = t.findIndex(x => x.dataset.tab === tab), n = t[(i + (e.key === "ArrowRight" ? 1 : t.length - 1)) % t.length];
    n.focus(); select(n.dataset.tab);
  });
  function select(k) { tab = k; $$(".tab", tabsEl).forEach(b => b.setAttribute("aria-selected", b.dataset.tab === k)); k === "overview" ? loadOverview() : loadResource(k); }

  const spinner = '<div class="state-box"><div class="spinner"></div><p>Loading…</p></div>';
  function failBox(err, retry) {
    if (Api.handleUnauthorized(err)) return;
    view.innerHTML = `<div class="state-box"><i class="fa-solid fa-plug-circle-xmark big" aria-hidden="true"></i><p>${esc(err.message)}</p><button class="btn btn-secondary" id="retryBtn" type="button">Try again</button></div>`;
    $("#retryBtn").addEventListener("click", retry);
  }

  /* ---------- Overview ---------- */
  const STAT_LABELS = { total_users: ["Total users", "fa-users", ""], total_conversations: ["Total conversations", "fa-comments", "teal"], total_diseases: ["Diseases", "fa-virus", "amber"], total_faqs: ["FAQs", "fa-circle-question", "green"] };
  async function loadOverview() {
    view.innerHTML = spinner;
    try {
      const res = await Api.admin.stats(); const s = res.stats || res;
      const known = Object.keys(STAT_LABELS).filter(k => s[k] !== undefined);
      view.innerHTML = `<div class="stat-grid">${known.map(k => `<div class="card stat"><div class="icon-tile ${STAT_LABELS[k][2]}"><i class="fa-solid ${STAT_LABELS[k][1]}" aria-hidden="true"></i></div>
        <div><div class="num">${esc(s[k])}</div><div class="lbl">${STAT_LABELS[k][0]}</div></div></div>`).join("")}</div>
        ${known.length ? "" : '<div class="state-box"><p>The server returned no statistics.</p></div>'}
        <div class="grid grid-3">${Object.entries(RESOURCES).slice(0, 3).map(([k, r]) => `<button class="card link-card" type="button" data-go="${k}" style="text-align:left;font:inherit;cursor:pointer"><div class="icon-tile"><i class="fa-solid ${r.icon}" aria-hidden="true"></i></div><h3>Manage ${esc(r.plural.toLowerCase())}</h3><p class="muted">Add, edit or remove entries.</p></button>`).join("")}</div>`;
      $$("[data-go]", view).forEach(b => b.addEventListener("click", () => select(b.dataset.go)));
    } catch (err) { failBox(err, loadOverview); }
  }

  /* ---------- Resource tables ---------- */
  const cell = v => Array.isArray(v) ? v.join(", ") : typeof v === "boolean" ? (v ? "Yes" : "No") : (v ?? "");
  async function loadResource(k) {
    const r = RESOURCES[k]; view.innerHTML = spinner;
    try {
      const res = await Api.admin.list(k);
      rows = res.items || res.data || (Array.isArray(res) ? res : []);
      renderTable(k);
    } catch (err) { failBox(err, () => loadResource(k)); }
  }
  function renderTable(k) {
    const r = RESOURCES[k];
    view.innerHTML = `<div class="row-between"><h2 style="margin:0;font-size:1.3rem">${esc(r.plural)} <span class="muted" style="font-size:.95rem">(${rows.length})</span></h2>
      <button class="btn btn-primary" id="addBtn" type="button"><i class="fa-solid fa-plus" aria-hidden="true"></i> Add ${esc(r.label.toLowerCase())}</button></div>
      ${rows.length ? `<div class="table-wrap"><table class="data"><thead><tr>${r.cols.map(c => `<th scope="col">${esc(c.charAt(0).toUpperCase() + c.slice(1))}</th>`).join("")}<th scope="col"><span class="sr-only">Actions</span></th></tr></thead>
      <tbody>${rows.map(row => `<tr data-id="${esc(row[r.id])}">${r.cols.map(c => `<td><span class="clip">${esc(cell(row[c]))}</span></td>`).join("")}
        <td class="actions"><button class="btn btn-secondary btn-sm" data-act="edit" type="button">Edit</button>
        <button class="btn btn-secondary btn-sm" data-act="delete" type="button">Delete</button></td></tr>`).join("")}</tbody></table></div>`
      : `<div class="state-box"><i class="fa-regular fa-folder-open big" aria-hidden="true"></i><p>No ${esc(r.plural.toLowerCase())} yet. Add the first one.</p></div>`}`;
    $("#addBtn").addEventListener("click", () => openForm(k, null));
  }
  view.addEventListener("click", async e => {
    const b = e.target.closest("[data-act]"); if (!b || tab === "overview") return;
    const r = RESOURCES[tab], id = b.closest("tr").dataset.id, row = rows.find(x => String(x[r.id]) === id);
    if (b.dataset.act === "edit") openForm(tab, row);
    if (b.dataset.act === "delete") {
      const name = row.name || row.title || row.question || row.code || "this entry";
      if (!await confirmDialog({ title: `Delete ${r.label.toLowerCase()}?`, message: `"${name}" will be permanently removed.` })) return;
      try { await Api.admin.remove(tab, id); toast(r.label + " deleted", "success"); loadResource(tab); }
      catch (err) { if (!Api.handleUnauthorized(err)) toast(err.message, "error"); }
    }
  });

  /* ---------- Add / edit form ---------- */
  const modal = $("#formModal"), form = $("#entryForm");
  function openForm(k, row) {
    const r = RESOURCES[k]; editing = { k, row };
    $("#formTitle").textContent = (row ? "Edit " : "Add ") + r.label.toLowerCase();
    $("#formFields").innerHTML = r.fields.map(f => {
      const v = row ? row[f.k] : "", id = "f_" + f.k;
      if (f.t === "check") return `<div class="form-field"><label class="check"><input type="checkbox" id="${id}" ${(row ? v : true) ? "checked" : ""}> ${esc(f.l)}</label></div>`;
      let ctl;
      if (f.t === "textarea") ctl = `<textarea class="textarea" id="${id}" ${f.req ? "required" : ""}>${esc(v)}</textarea>`;
      else if (f.t === "lines") ctl = `<textarea class="textarea" id="${id}">${esc(Array.isArray(v) ? v.join("\n") : v)}</textarea>`;
      else if (f.t === "lang") ctl = `<select class="select" id="${id}">${Object.entries(LANGUAGES).map(([c, l]) => `<option value="${c}" ${v === c ? "selected" : ""}>${l.name}</option>`).join("")}</select>`;
      else ctl = `<input class="input" id="${id}" type="${f.t === "url" ? "url" : "text"}" value="${esc(v)}" ${f.req ? "required" : ""}>`;
      return `<div class="form-field"><label for="${id}">${esc(f.l)}</label>${ctl}</div>`;
    }).join("");
    $("#formError").hidden = true; openModal(modal);
  }
  form.addEventListener("submit", async e => {
    e.preventDefault();
    const { k, row } = editing, r = RESOURCES[k], data = {};
    for (const f of r.fields) {
      const el = $("#f_" + f.k);
      data[f.k] = f.t === "check" ? el.checked : f.t === "lines" ? el.value.split("\n").map(s => s.trim()).filter(Boolean) : el.value.trim();
      if (f.req && !data[f.k]) { $("#formError").hidden = false; $("#formError span").textContent = `${f.l} is required.`; el.focus(); return; }
    }
    const btn = $("#saveBtn"); btn.disabled = true;
    try {
      row ? await Api.admin.update(k, row[r.id], data) : await Api.admin.create(k, data);
      closeModal(modal); toast(r.label + (row ? " updated" : " added"), "success"); loadResource(k);
    } catch (err) {
      if (Api.handleUnauthorized(err)) return;
      $("#formError").hidden = false; $("#formError span").textContent = err.message;
    } finally { btn.disabled = false; }
  });

  loadOverview();
})();
