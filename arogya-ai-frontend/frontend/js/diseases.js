/* ==========================================================================
   diseases.js — Health Awareness Library: searchable diseases directory
   + verified public health education articles from GET /api/health-info.
   ========================================================================== */
(() => {
  const { $, $$, esc, toast, openModal } = PHC;

  /* Built-in reference (English only). Used ONLY when the API is unreachable. */
  const REFERENCE = [
    { id: "dengue", name: "Dengue", category: "Mosquito-borne", description: "A viral infection spread by Aedes mosquitoes that bite mostly during the day.",
      symptoms: ["Sudden high fever", "Severe headache and pain behind the eyes", "Muscle and joint pain", "Nausea and skin rash"],
      prevention: ["Empty containers holding stagnant water at least once a week", "Use repellent and wear long sleeves", "Fit window and door screens or use bed nets"] },
    { id: "malaria", name: "Malaria", category: "Mosquito-borne", description: "A parasitic infection passed on by the bite of infected Anopheles mosquitoes.",
      symptoms: ["Fever with chills and sweating", "Headache", "Vomiting and tiredness"],
      prevention: ["Sleep under insecticide-treated nets", "Drain standing water near homes", "Get tested promptly for any fever in a malaria area"] },
    { id: "chikungunya", name: "Chikungunya", category: "Mosquito-borne", description: "A viral disease spread by Aedes mosquitoes, known for severe joint pain.",
      symptoms: ["Sudden fever", "Severe joint pain and swelling", "Headache, muscle pain and rash"],
      prevention: ["Remove stagnant water around the home", "Use repellent and protective clothing", "Use screens or nets, especially in the daytime"] },
    { id: "diabetes", name: "Diabetes", category: "Non-communicable", description: "A long-term condition in which blood sugar stays too high.",
      symptoms: ["Increased thirst and frequent urination", "Tiredness and blurred vision", "Slow-healing wounds", "Unexplained weight loss"],
      prevention: ["Keep a healthy body weight", "Be active most days of the week", "Choose whole foods and limit sugary drinks", "Get regular blood sugar screening"] },
    { id: "hypertension", name: "Hypertension", category: "Non-communicable", description: "High blood pressure, often called a silent condition because it may cause no symptoms.",
      symptoms: ["Often none", "Headaches or dizziness in some people", "Very high readings can cause chest pain or breathlessness"],
      prevention: ["Reduce salt in food", "Stay physically active", "Avoid tobacco and limit alcohol", "Have blood pressure checked regularly"] },
    { id: "tuberculosis", name: "Tuberculosis", category: "Respiratory", description: "A bacterial infection that mainly affects the lungs and spreads through the air.",
      symptoms: ["Cough lasting more than two weeks", "Fever and night sweats", "Weight loss", "Blood in sputum"],
      prevention: ["Get tested if a cough lasts more than two weeks", "Complete the full course of treatment", "Cover coughs and keep rooms ventilated", "BCG vaccination for infants"] },
    { id: "influenza", name: "Influenza", category: "Respiratory", description: "A contagious viral infection of the nose, throat and lungs, also called the flu.",
      symptoms: ["Fever and chills", "Cough and sore throat", "Body aches and tiredness", "Runny nose"],
      prevention: ["Yearly flu vaccination", "Wash hands often", "Cover coughs and sneezes", "Stay home when unwell"] },
    { id: "typhoid", name: "Typhoid", category: "Water and food-borne", description: "A bacterial infection caused by Salmonella Typhi, spread through contaminated food and water.",
      symptoms: ["Fever that rises over several days", "Weakness and headache", "Stomach pain", "Constipation or diarrhoea"],
      prevention: ["Drink boiled or treated water", "Wash hands before eating and after using the toilet", "Eat freshly cooked food", "Typhoid vaccination"] },
    { id: "cholera", name: "Cholera", category: "Water and food-borne", description: "An intestinal infection that causes severe watery diarrhoea and can lead to dehydration.",
      symptoms: ["Profuse watery diarrhoea", "Vomiting", "Leg cramps", "Signs of dehydration such as extreme thirst"],
      prevention: ["Use safe drinking water and proper sanitation", "Wash hands with soap", "Start oral rehydration solution early and seek care quickly", "Oral cholera vaccine in high-risk areas"] },
    { id: "chickenpox", name: "Chickenpox", category: "Vaccine-preventable", description: "A highly contagious viral illness that causes an itchy blister-like rash.",
      symptoms: ["Itchy rash with fluid-filled blisters", "Fever", "Tiredness and loss of appetite"],
      prevention: ["Varicella vaccination", "Keep the person at home until all blisters have crusted", "Avoid contact with pregnant women and people with weak immunity"] }
  ];

  const grid = $("#diseaseGrid"), searchEl = $("#diseaseSearch"), filterEl = $("#categoryFilters"), countEl = $("#resultCount"), banner = $("#sourceBanner");
  const articleGrid = $("#articleGrid"), articleSearch = $("#articleSearch"), articleCatFilters = $("#articleCatFilters");
  let diseases = [], articles = [], category = "All", articleCategory = "All", usingFallback = false;

  const asList = v => Array.isArray(v) ? v : (typeof v === "string" && v ? v.split(/\r?\n/).filter(Boolean) : []);
  const norm = d => ({ ...d, symptoms: asList(d.symptoms), prevention: asList(d.prevention) });
  const fmtBody = text => esc(text || "").replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/\n/g, "<br>");

  /* ---------- Tabs ---------- */
  function switchTab(tab) {
    $$("[data-lib-tab]").forEach(t => {
      const active = t.dataset.libTab === tab;
      t.classList.toggle("active", active);
      t.setAttribute("aria-selected", active);
    });
    $("#diseasesPanel").hidden = tab !== "diseases";
    $("#articlesPanel").hidden = tab !== "articles";
    if (tab === "articles" && !articles.length) loadArticles();
  }
  $$("[data-lib-tab]").forEach(t => t.addEventListener("click", () => switchTab(t.dataset.libTab)));

  /* ---------- Diseases ---------- */
  function skeletons() { grid.innerHTML = Array.from({ length: 6 }, () => '<div class="skeleton" aria-hidden="true"></div>').join(""); grid.setAttribute("aria-busy", "true"); }

  async function load() {
    skeletons(); banner.hidden = true; $("#emptyState").hidden = true;
    try {
      const res = await Api.diseases({ lang: Lang.current });
      diseases = (res.diseases || res.items || []).map(norm); usingFallback = false;
    } catch (err) {
      diseases = REFERENCE.map(norm); usingFallback = true;
      banner.hidden = false;
      $("#bannerText").textContent = (err.kind === "network" ? "The server is not reachable, so this is a built-in English reference list, not live data from the backend. " : err.message + " ") + (Lang.current !== "en" ? "Translated content needs the backend." : "");
    }
    grid.removeAttribute("aria-busy");
    buildFilters(); render();
  }

  function buildFilters() {
    const cats = ["All", ...new Set(diseases.map(d => d.category).filter(Boolean))];
    if (!cats.includes(category)) category = "All";
    filterEl.innerHTML = cats.map(c => `<button type="button" class="chip" aria-pressed="${c === category}" data-cat="${esc(c)}">${esc(c)}</button>`).join("");
  }

  function render() {
    const q = searchEl.value.trim().toLowerCase();
    const shown = diseases.filter(d => (category === "All" || d.category === category) &&
      (!q || [d.name, d.category, d.description, ...d.symptoms, ...d.prevention].join(" ").toLowerCase().includes(q)));
    countEl.textContent = `${shown.length} ${shown.length === 1 ? "disease" : "diseases"} shown`;
    $("#emptyState").hidden = shown.length > 0;
    grid.innerHTML = shown.map(d => `<article class="card disease-card">
      <div><p class="sub">${esc(d.category || "General")}</p><h3>${esc(d.name)}</h3></div>
      <p class="muted" style="font-size:.94rem">${esc(d.description)}</p>
      <div><strong style="font-size:.86rem">Common symptoms</strong><ul>${d.symptoms.slice(0, 3).map(s => `<li>${esc(s)}</li>`).join("")}</ul></div>
      <div><strong style="font-size:.86rem">Prevention</strong><ul>${d.prevention.slice(0, 2).map(s => `<li>${esc(s)}</li>`).join("")}</ul></div>
      <button class="btn btn-secondary btn-sm" type="button" data-id="${esc(d.id)}">Learn more about ${esc(d.name)}</button></article>`).join("");
  }

  /* ---------- Health Education Articles ---------- */
  async function loadArticles() {
    articleGrid.innerHTML = Array.from({ length: 3 }, () => '<div class="skeleton" style="height:180px" aria-hidden="true"></div>').join("");
    try {
      const res = await Api.healthInfo({ lang: Lang.current });
      articles = res.articles || res.items || [];
      const cats = ["All", ...new Set(articles.map(a => a.category).filter(Boolean))];
      articleCatFilters.innerHTML = cats.map(c => `<button type="button" class="chip" aria-pressed="${c === articleCategory}" data-acat="${esc(c)}">${esc(c)}</button>`).join("");
      renderArticles();
    } catch (err) {
      articleGrid.innerHTML = `<div class="alert alert-warning" style="grid-column:1/-1"><i class="fa-solid fa-plug-circle-xmark"></i><span>${esc(err.message)}</span></div>`;
    }
  }

  function renderArticles() {
    const q = articleSearch.value.trim().toLowerCase();
    const shown = articles.filter(a => (articleCategory === "All" || a.category === articleCategory) &&
      (!q || `${a.title} ${a.category} ${a.content}`.toLowerCase().includes(q)));
    $("#articleEmpty").hidden = shown.length > 0;
    articleGrid.innerHTML = shown.map(a => `<article class="card disease-card">
      <div><p class="sub">${esc(a.category || "Guide")}</p><h3>${esc(a.title)}</h3></div>
      <p class="muted" style="font-size:.93rem">${esc((a.content || "").replace(/\*\*/g, "").slice(0, 175))}…</p>
      <button class="btn btn-secondary btn-sm" type="button" data-article-id="${esc(a.id)}">Read guide</button></article>`).join("");
  }

  /* ---------- Detail Modal ---------- */
  const modal = $("#diseaseModal");
  function fillModal(d) {
    $("#modalTitle").textContent = d.name; $("#modalCategory").textContent = d.category || "General";
    $("#modalBody").innerHTML = `<p>${esc(d.overview || d.description)}</p>
      <div class="detail-cols"><div><h3>Common symptoms</h3><ul class="tick-list">${d.symptoms.map(s => `<li>${esc(s)}</li>`).join("")}</ul></div>
      <div><h3>Prevention</h3><ul class="tick-list">${d.prevention.map(s => `<li>${esc(s)}</li>`).join("")}</ul></div></div>
      ${asList(d.when_to_seek_help).length ? `<h3 style="margin-top:1.25rem">When to seek medical help</h3><ul class="tick-list warn">${asList(d.when_to_seek_help).map(s => `<li>${esc(s)}</li>`).join("")}</ul>` : ""}
      ${asList(d.sources).length ? `<p class="hint" style="margin-top:1rem">Sources: ${asList(d.sources).map(s => esc(typeof s === "string" ? s : s.title || s.name)).join(", ")}</p>` : ""}
      <p class="hint" style="margin-top:1rem">General awareness information only, not medical advice.</p>`;
    $("#askBot").href = "chatbot.html?q=" + encodeURIComponent("Tell me about " + d.name);
  }
  async function openDetail(id) {
    const base = diseases.find(d => String(d.id) === String(id)); if (!base) return;
    fillModal(base); openModal(modal);
    if (usingFallback) return;
    try {
      const res = await Api.disease(base.id, { lang: Lang.current });
      if (res.disease && !modal.hidden) fillModal(norm({ ...base, ...res.disease }));
    } catch (err) { toast("Showing summary only: " + err.message, "error"); }
  }
  function openArticle(id) {
    const a = articles.find(x => String(x.id) === String(id)); if (!a) return;
    $("#modalTitle").textContent = a.title;
    $("#modalCategory").textContent = a.category || "Health Guide";
    $("#modalBody").innerHTML = `<div style="line-height:1.7">${fmtBody(a.content)}</div>
      ${a.source ? `<p class="hint" style="margin-top:1rem">Source: <a href="${esc(a.source.url)}" target="_blank" rel="noopener noreferrer">${esc(a.source.name)}</a></p>` : ""}
      <p class="hint" style="margin-top:.75rem">General public health awareness information only, not medical advice.</p>`;
    $("#askBot").href = "chatbot.html?q=" + encodeURIComponent("Tell me more about " + a.title);
    openModal(modal);
  }

  /* ---------- Events ---------- */
  searchEl.addEventListener("input", render);
  filterEl.addEventListener("click", e => { const b = e.target.closest("[data-cat]"); if (!b) return; category = b.dataset.cat; buildFilters(); render(); });
  grid.addEventListener("click", e => { const b = e.target.closest("[data-id]"); if (b) openDetail(b.dataset.id); });
  $("#clearSearch").addEventListener("click", () => { searchEl.value = ""; category = "All"; buildFilters(); render(); searchEl.focus(); });
  $("#retryLoad").addEventListener("click", load);

  articleSearch.addEventListener("input", renderArticles);
  articleCatFilters.addEventListener("click", e => {
    const b = e.target.closest("[data-acat]"); if (!b) return;
    articleCategory = b.dataset.acat;
    $$("[data-acat]", articleCatFilters).forEach(x => x.setAttribute("aria-pressed", x.dataset.acat === articleCategory));
    renderArticles();
  });
  articleGrid.addEventListener("click", e => { const b = e.target.closest("[data-article-id]"); if (b) openArticle(b.dataset.articleId); });

  document.addEventListener("langchange", () => { load(); if (!$("#articlesPanel").hidden) loadArticles(); });

  const params = new URLSearchParams(location.search);
  if (params.get("q")) searchEl.value = params.get("q");
  if (params.get("cat")) category = params.get("cat");
  load();
  if (params.get("tab") === "articles") switchTab("articles");
})();
