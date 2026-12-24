/**
 * Scholar GUI - Search tab
 *
 * Submits the query to /api/search and renders the results. All search
 * logic (query parsing, engine selection, ranking) belongs to the package's
 * ScholarSearchEngine behind that endpoint -- this file only renders.
 *
 * COMPASS 2026-09-10 (L653, L345): the Advanced block (query syntax, search
 * source, Ignore-cache, CrossRef status) is collapsed by default. The
 * search source and the "Ignore cache" checkbox are wired into the request
 * here (mode + no_cache are existing /api/search params). Each result with a
 * DOI offers "Build citation graph", which prefills the Graph tab's DOI and
 * jumps there -- graph creation from a search result, the demotion path.
 *
 * SLICE 2 (old-direct parity, CCT4130 slice-1): sorter + source filter +
 * bulk/pipeline pills over the results. Sort/filter re-render the cached
 * result set locally (no refetch); the pills POST to the EXISTING library
 * save/save-bulk/enrich endpoints -- search adds no backend of its own.
 * Selection is keyed by DOI-or-title so it survives re-sorts.
 */
document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("searchForm");
  if (!form) return;

  const input = document.getElementById("searchInput");
  // Old-direct parity 2026-10-24: the query is a textarea. Enter (no
  // Shift) submits the form; Shift+Enter inserts a newline. Ctrl+K /
  // Cmd+K (the in-field badge) focuses the box from anywhere.
  if (input && input.tagName === "TEXTAREA") {
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey && !e.ctrlKey && !e.metaKey) {
        e.preventDefault();
        form.requestSubmit();
      }
    });
  }
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      const tag = (document.activeElement || {}).tagName;
      if (tag === "INPUT" || tag === "TEXTAREA") return;
      e.preventDefault();
      if (input) input.focus();
    }
  });
  const maxResults = document.getElementById("searchMaxResults");
  const modeSelect = document.getElementById("searchMode");
  const sourcesGrid = document.getElementById("searchSourcesGrid");
  // Slice 2 (old-direct unification): the Filters number inputs. Empty
  // means unbounded; non-empty values travel under the hub param names.
  const filterInputs = {
    year_from: document.getElementById("searchYearFrom"),
    year_to: document.getElementById("searchYearTo"),
    min_citations: document.getElementById("searchMinCitations"),
    max_citations: document.getElementById("searchMaxCitations"),
    min_impact_factor: document.getElementById("searchMinImpact"),
    max_impact_factor: document.getElementById("searchMaxImpact"),
  };
  const noCache = document.getElementById("searchNoCache");
  const loading = document.getElementById("searchLoading");
  const errorBox = document.getElementById("searchError");
  const errorMessage = document.getElementById("searchErrorMessage");
  const retryBtn = document.getElementById("searchRetryBtn");
  const results = document.getElementById("searchResults");
  const resultsContent = document.getElementById("searchResultsContent");
  // Pre-search empty state (operator 2026-10-22): hidden on first submit,
  // never re-shown — zero-result searches use the in-results empty-message.
  const emptyState = document.getElementById("searchEmptyState");
  const stats = document.getElementById("searchStats");
  const sortSelect = document.getElementById("searchSort");
  const sourceFilter = document.getElementById("searchSourceFilter");
  const selectAll = document.getElementById("searchSelectAll");
  const saveSelectedBtn = document.getElementById("searchSaveSelected");
  const enrichSelectedBtn = document.getElementById("searchEnrichSelected");
  const bulkStatus = document.getElementById("searchBulkStatus");
  // Slice 11 (old-direct unification): PDFs bulk pill -- hub downloads
  // OA PDFs for the checked rows.
  const downloadPdfsBtn = document.getElementById("searchDownloadPdfs");
  // Slice 3 (old-direct unification): the results-header tools -- abstract
  // truncated/full toggle, open-selected-URLs, export-selected-BibTeX.
  const abstractToggle = document.getElementById("searchAbstractToggle");
  const openUrlsBtn = document.getElementById("searchOpenUrls");
  const exportBibtexBtn = document.getElementById("searchExportBibtex");
  // Old-direct U1: the `?` syntax-help toggle. The panel heading is
  // server-rendered (translated); only the operator lists come from the
  // endpoint (hub serves them EN-only -- KEEP). Fetched once; a failed
  // fetch leaves the panel hidden so help can never break search.
  const syntaxToggle = document.getElementById("searchSyntaxToggle");
  const syntaxPanel = document.getElementById("searchSyntaxPanel");
  const syntaxList = document.getElementById("searchSyntaxList");
  const syntaxExamples = document.getElementById("searchSyntaxExamples");
  let syntaxLoaded = false;
  function renderSyntaxHelp(doc) {
    const frag = document.createDocumentFragment();
    Object.values(doc.syntax || {}).forEach((op) => {
      const dt = document.createElement("dt");
      dt.textContent = [op.short, op.long].filter(Boolean).join(" / ");
      dt.className = "syntax-help-panel__insert";
      dt.setAttribute("role", "button");
      dt.setAttribute("tabindex", "0");
      dt.addEventListener("click", () => insertSyntaxToken(op.short || op.long));
      dt.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); insertSyntaxToken(op.short || op.long); }
      });
      const dd = document.createElement("dd");
      dd.textContent = [op.description, op.include_example || op.example, op.exclude_example]
        .filter(Boolean).join(" — ");
      frag.append(dt, dd);
    });
    return frag;
  }
  // Catch-up: old-direct clickable operator chips. Inserts the flag at
  // the cursor (appending with a space when the box is non-empty).
  function insertSyntaxToken(token) {
    if (!token || !input) return;
    const insert = token.trim() + " ";
    const start = typeof input.selectionStart === "number" ? input.selectionStart : input.value.length;
    const end = typeof input.selectionEnd === "number" ? input.selectionEnd : input.value.length;
    const before = input.value.slice(0, start);
    const after = input.value.slice(end);
    const spacer = before && !before.endsWith(" ") ? " " : "";
    input.value = before + spacer + insert + after;
    const caret = (before + spacer + insert).length;
    input.focus();
    try { input.setSelectionRange(caret, caret); } catch (err) { /* older WebViews */ }
  }
  function renderSyntaxExamples(doc) {
    const frag = document.createDocumentFragment();
    (doc.examples || []).forEach((ex) => {
      const item = document.createElement("div");
      item.className = "syntax-help-panel__example";
      const q = document.createElement("code");
      q.textContent = ex.query;
      const d = document.createElement("span");
      d.textContent = ex.description;
      item.append(q, document.createTextNode(" — "), d);
      frag.append(item);
    });
    return frag;
  }
  if (syntaxToggle && syntaxPanel) {
    syntaxToggle.addEventListener("click", async () => {
      const opening = syntaxPanel.hidden;
      syntaxToggle.setAttribute("aria-expanded", String(opening));
      if (!opening) {
        syntaxPanel.hidden = true;
        return;
      }
      syntaxPanel.hidden = false;
      if (syntaxLoaded) return;
      try {
        const resp = await fetch(`${STX_MOUNT}/api/search/syntax-help`);
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const doc = await resp.json();
        if (syntaxList) syntaxList.replaceChildren(renderSyntaxHelp(doc));
        if (syntaxExamples) syntaxExamples.replaceChildren(renderSyntaxExamples(doc));
        syntaxLoaded = true;
      } catch (err) {
        console.warn("syntax help unavailable:", err);
        syntaxPanel.hidden = true;
        syntaxToggle.setAttribute("aria-expanded", "false");
      }
    });
  }
  let abstractFull = false;
  const ABSTRACT_TRUNCATE_AT = 300;

  // The last fetched result set (engine order = relevance) plus the user's
  // selection, keyed by DOI-or-title so re-sorts keep the checked rows.
  let lastPapers = [];
  let lastNotes = {};
  const selected = new Set();
  const GRAPH_SEED_LIMIT = 20;
  let graphSelectionError = false;
  let bulkBusy = false;
  let pageState = null;
  let pageBusy = false;
  let searchRequestId = 0;
  const paginationPanel = document.getElementById("searchPagination");
  const paginationStatus = document.getElementById("searchPaginationStatus");
  const loadMoreButton = document.getElementById("searchLoadMore");

  // Enrichment fans one request per paper; cap the pipeline pill so one
  // click cannot queue hundreds of sequential enrichment runs.
  const ENRICH_LIMIT = 20;

  const show = (el) => el && el.classList.remove("hidden");
  const hide = (el) => el && el.classList.add("hidden");
  // Old-direct U2: the queue-status chrome. Hub's progressive_loading
  // panel shape (per-engine status + counts), bound to the response's
  // metadata.engine_events that the view collects from the pipeline's
  // on_progress callback. Hidden until a search runs; counts are numbers
  // and engine names are proper nouns, so no i18n strings are needed.
  const queuePanel = document.getElementById("searchQueuePanel");
  const queueEngines = document.getElementById("searchQueueEngines");
  const queueActive = document.getElementById("searchQueueActive");
  const queueTotal = document.getElementById("searchQueueTotal");
  function resetQueue() {
    if (queueActive) queueActive.textContent = "…";
    if (queueTotal) queueTotal.textContent = "…";
    if (queueEngines) queueEngines.replaceChildren();
  }
  // Old-direct parity slice 2: pipeline stepper state machine (port of
  // hub _toolbar-status.ts). Ready -> Searching (timer) -> Done (count +
  // elapsed, auto-reset). Pure interface over the fetch below.
  let searchStartTime = 0;
  let timerInterval = null;
  function stepperEls() {
    return {
      step1: document.getElementById("searchStep1"),
      step2: document.getElementById("searchStep2"),
      step3: document.getElementById("searchStep3"),
      line1: document.getElementById("searchLine1"),
      line2: document.getElementById("searchLine2"),
      text2: document.getElementById("searchStepText2"),
      text3: document.getElementById("searchStepText3"),
      timer: document.getElementById("searchTimer"),
    };
  }
  function stepperSearching() {
    const e = stepperEls();
    e.step1.classList.remove("active");
    e.step1.classList.add("complete");
    e.step2.classList.add("active", "searching");
    e.step3.classList.remove("active", "complete", "done");
    e.line1.classList.add("active");
    searchStartTime = Date.now();
    if (timerInterval) clearInterval(timerInterval);
    if (e.timer) {
      e.timer.textContent = "0s";
      timerInterval = setInterval(() => {
        const el = document.getElementById("searchTimer");
        if (el) el.textContent = `${Math.floor((Date.now() - searchStartTime) / 1000)}s`;
      }, 500);
    }
  }
  function stepperDone(count) {
    const e = stepperEls();
    const elapsed = Math.floor((Date.now() - searchStartTime) / 1000);
    if (timerInterval) { clearInterval(timerInterval); timerInterval = null; }
    if (e.timer) e.timer.textContent = `${elapsed}s`;
    e.step1.classList.remove("active", "searching");
    e.step1.classList.add("complete");
    e.step2.classList.remove("active", "searching");
    e.step2.classList.add("complete");
    e.step3.classList.remove("active", "searching");
    e.step3.classList.add("done");
    e.line1.classList.add("active");
    e.line2.classList.add("active");
    if (e.text3) e.text3.textContent = `Done (${count}, ${elapsed}s)`;
    setTimeout(stepperReset, 5000);
  }
  function stepperReset() {
    if (timerInterval) { clearInterval(timerInterval); timerInterval = null; }
    const e = stepperEls();
    e.step1.classList.remove("complete", "searching", "done");
    e.step1.classList.add("active");
    e.step2.classList.remove("active", "complete", "searching", "done");
    e.step3.classList.remove("active", "complete", "searching", "done");
    e.line1.classList.remove("active");
    e.line2.classList.remove("active");
    if (e.text2) e.text2.textContent = "Searching";
    if (e.text3) e.text3.textContent = "Done";
    if (e.timer) e.timer.textContent = "";
  }

  function fillQueue(metadata) {
    const events = (metadata && metadata.engine_events) || [];
    let active = 0;
    let total = 0;
    if (queueEngines) {
      const frag = document.createDocumentFragment();
      events.forEach((ev) => {
        if (ev.status === "loading") active += 1;
        total += Number(ev.count) || 0;
        const row = document.createElement("div");
        row.className = "search-queue__engine";
        row.dataset.status = ev.status;
        const dot = document.createElement("span");
        dot.className = "search-queue__dot";
        dot.setAttribute("aria-hidden", "true");
        const name = document.createElement("span");
        name.className = "search-queue__name";
        name.textContent = ev.engine;
        const count = document.createElement("span");
        count.className = "search-queue__count";
        count.textContent = String(ev.count);
        row.append(dot, name, count);
        frag.append(row);
      });
      queueEngines.replaceChildren(frag);
    }
    if (queueActive) queueActive.textContent = String(active);
    if (queueTotal) queueTotal.textContent = String(total);
  }

  // Error fallback (UX standard): the error box retries the operation that
  // failed, not just dismisses it. Each failure site passes its own retry;
  // validation messages pass none, so the retry button stays hidden for
  // mistakes the user must fix by hand (empty query).
  let retryAction = null;

  function showError(message, retry) {
    errorMessage.textContent = message;
    retryAction = typeof retry === "function" ? retry : null;
    if (retryBtn) retryBtn.classList.toggle("hidden", !retryAction);
    show(errorBox);
  }

  if (retryBtn) {
    retryBtn.addEventListener("click", () => {
      if (!retryAction) return;
      hide(errorBox);
      retryAction();
    });
  }

  // Old-direct U3: source-selection persistence. The visitor path is
  // localStorage (their browser owns it); the file-user path is the
  // server endpoint (user-root JSON, no UserPreference model). On change
  // both are written; on load localStorage wins when present, otherwise
  // the server value restores, otherwise the checked-by-default grid
  // stays untouched. Failures are silent (console.warn) -- persistence
  // must never break search.
  const SOURCE_PREFS_KEY = "scitex-scholar:sources";
  function readGridSources() {
    if (!sourcesGrid) return null;
    return Array.from(sourcesGrid.querySelectorAll("input.source-toggle"))
      .filter((box) => box.checked)
      .map((box) => box.value);
  }
  function applyGridSources(names) {
    if (!sourcesGrid || !Array.isArray(names)) return false;
    const wanted = new Set(names);
    let applied = false;
    sourcesGrid.querySelectorAll("input.source-toggle").forEach((box) => {
      if (wanted.has(box.value)) {
        if (!box.checked) { box.checked = true; applied = true; }
      } else if (box.checked) { box.checked = false; applied = true; }
    });
    return applied;
  }
  async function persistSources() {
    const names = readGridSources();
    if (!names) return;
    try {
      localStorage.setItem(SOURCE_PREFS_KEY, JSON.stringify(names));
    } catch (err) { console.warn("source prefs localStorage unavailable:", err); }
    try {
      await fetch(`${STX_MOUNT}/api/preferences/sources`, {
        method: "POST",
        headers: csrfHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ sources: names }),
      });
    } catch (err) { console.warn("source prefs server save unavailable:", err); }
  }
  async function restoreSources() {
    try {
      const raw = localStorage.getItem(SOURCE_PREFS_KEY);
      if (raw && applyGridSources(JSON.parse(raw))) return;
    } catch (err) { console.warn("source prefs localStorage unreadable:", err); }
    try {
      const resp = await fetch(`${STX_MOUNT}/api/preferences/sources`);
      if (!resp.ok) return;
      const doc = await resp.json();
      if (doc.sources && Object.keys(doc.sources).length) {
        applyGridSources(Array.isArray(doc.sources) ? doc.sources : Object.keys(doc.sources));
      }
    } catch (err) { console.warn("source prefs server restore unavailable:", err); }
  }
  if (sourcesGrid) {
    sourcesGrid.addEventListener("change", () => { persistSources(); });
    restoreSources();
  }

  // CSRF: same pattern as library.js -- the mounted hub enables
  // CsrfViewMiddleware; standalone has no token and needs no header.
  function csrfHeaders(extra) {
    const headers = Object.assign({}, extra);
    const csrfInput = document.querySelector('input[name="csrfmiddlewaretoken"]');
    const csrf = csrfInput ? csrfInput.value : "";
    if (csrf) headers["X-CSRFToken"] = csrf;
    return headers;
  }

  function paperKey(paper, index) {
    if (paper.doi) return `doi:${paper.doi}`;
    if (paper.arxiv_id) return `arxiv:${paper.arxiv_id}`;
    if (paper.title) return `title:${paper.title}`;
    return `index:${index}`;
  }

  function formatAuthors(paper) {
    const authors = paper.authors || [];
    if (!authors.length) return scholarT("Unknown authors");
    const names = authors.map((a) =>
      typeof a === "string" ? a : a.name || "",
    );
    return names.length > 3
      ? `${names.slice(0, 3).join(", ")} et al.`
      : names.join(", ");
  }

  /**
   * Operator 2026-10-23 (seed-only Graph tab): the per-result action
   * jumps to the Graph tab and asks the graph manager to build
   * directly at the fixed width -- no DOI typing, no prefill-then-submit.
   * The manager may not be constructed yet, so the DOI rides a one-shot
   * event the manager consumes on init (same path as a stored seed).
   */
  function buildGraphFromDoi(doi) {
    if (!doi) return;
    const graphTab = document.querySelector(
      '.stx-content-tabs__tab[aria-controls="tab-graph"]',
    );
    if (graphTab) graphTab.click();
    document.dispatchEvent(
      new CustomEvent("scholar:build-graph", { detail: { doi } }),
    );
  }

  // The flat shape library_save accepts (same rows library_list returns).
  // Project sync (parity slice 3c): saves file into the header picker's
  // ?project= selection, mirroring hub old-direct's per-save project
  // filing. Absent selection stays user-scoped (project: undefined is
  // dropped by JSON.stringify, so the backend sees no project key).
  function currentProject() {
    try {
      return new URLSearchParams(window.location.search).get("project") || undefined;
    } catch (e) {
      return undefined;
    }
  }

  function savePayload(paper) {
    return {
      title: paper.title || "",
      authors: paper.authors || [],
      year: paper.year || null,
      doi: paper.doi || "",
      abstract: paper.abstract || "",
      venue: paper.venue || paper.journal || "",
      volume: paper.volume || "",
      issue: paper.issue || "",
      pages: paper.pages || "",
      publisher: paper.publisher || "",
      citation_count: paper.citation_count || null,
      project: currentProject(),
    };
  }

  async function saveOne(paper) {
    const resp = await fetch(`${STX_MOUNT}/api/library/save`, {
      method: "POST",
      headers: csrfHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify(savePayload(paper)),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.error || scholarT("Save failed"));
    return data.library_id;
  }

  function renderPaper(paper, index) {
    const item = document.createElement("div");
    item.className = "search-result";

    const row = document.createElement("div");
    row.className = "search-result__row";

    const check = document.createElement("input");
    check.type = "checkbox";
    check.className = "search-result__select";
    check.checked = selected.has(paperKey(paper, index));
    check.setAttribute("aria-label", scholarT("Save"));
    check.addEventListener("change", () => {
      const key = paperKey(paper, index);
      if (check.checked) selected.add(key);
      else selected.delete(key);
      syncSelectAll();
    });
    row.appendChild(check);

    const body = document.createElement("div");
    body.className = "search-result__body";

    const title = document.createElement("div");
    title.className = "search-result__title";
    // textContent, not innerHTML: titles and abstracts are third-party data.
    title.textContent = paper.title || scholarT("Untitled");
    body.appendChild(title);

    const meta = document.createElement("div");
    meta.className = "search-result__meta";
    const bits = [formatAuthors(paper)];
    if (paper.year) bits.push(String(paper.year));
    if (paper.journal) bits.push(paper.journal);
    if (paper.same_title_records) {
      bits.push(scholarT("Other records with this title: %(n)s", { n: paper.same_title_records }));
    }
    const sourceNames = window.ScholarSearchOrder.sourceNames(paper);
    if (sourceNames.length) bits.push(sourceNames.join(", "));
    bits.forEach((text) => {
      const span = document.createElement("span");
      span.textContent = text;
      meta.appendChild(span);
    });
    body.appendChild(meta);

    // DOI line: the DOI link plus a "Build citation graph" action.
    if (paper.doi) {
      const doiLine = document.createElement("div");
      doiLine.className = "search-result__meta";

      const link = document.createElement("a");
      link.href = `https://doi.org/${paper.doi}`;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = paper.doi;
      doiLine.appendChild(link);

      const graphBtn = document.createElement("button");
      graphBtn.type = "button";
      graphBtn.className = "search-result__graph-btn";
      graphBtn.textContent = scholarT("Build citation graph");
      graphBtn.addEventListener("click", () => buildGraphFromDoi(paper.doi));
      doiLine.appendChild(graphBtn);

      body.appendChild(doiLine);
    }

    if (paper.abstract) {
      const abstract = document.createElement("div");
      abstract.className = "search-result__abstract";
      // The full text rides the DOM so the header toggle flips length
      // without a refetch; textContent keeps third-party data inert.
      abstract.dataset.full = paper.abstract;
      abstract.textContent = abstractText(paper.abstract);
      body.appendChild(abstract);
    }

    // Per-result actions: Save to the library (slice-4 backend on the
    // search surface) beside the graph demotion path.
    const actions = document.createElement("div");
    actions.className = "search-result__actions";
    const saveBtn = document.createElement("button");
    saveBtn.type = "button";
    saveBtn.className = "search-result__save-btn";
    saveBtn.textContent = scholarT("Save");
    saveBtn.addEventListener("click", async () => {
      saveBtn.disabled = true;
      saveBtn.textContent = scholarT("Saving…");
      try {
        await saveOne(paper);
        saveBtn.textContent = scholarT("Saved");
      } catch (err) {
        saveBtn.disabled = false;
        saveBtn.textContent = scholarT("Save");
        showError(`${scholarT("Save failed")}: ${err.message}`, () => saveBtn.click());
      }
    });
    actions.appendChild(saveBtn);
    body.appendChild(actions);

    row.appendChild(body);
    item.appendChild(row);
    return item;
  }

  function viewPapers() {
    const source = sourceFilter ? sourceFilter.value : "";
    const order = sortSelect ? sortSelect.value : "relevance";
    let papers = lastPapers.map((paper, index) => ({ paper, index }));
    if (source) {
      papers = papers.filter(({ paper }) => window.ScholarSearchOrder.sourceNames(paper).includes(source));
    }
    return window.ScholarSearchOrder.sortEntries(papers, order);
  }

  function refreshSourceOptions() {
    if (!sourceFilter) return;
    const current = sourceFilter.value;
    // Capture the server-translated "All sources" label BEFORE replacing
    // the options -- after replaceChildren the static option is gone.
    const staticAll = sourceFilter.querySelector('option[value=""]');
    const allLabel =
      staticAll && staticAll.textContent ? staticAll.textContent : "All sources";
    const sources = [];
    lastPapers.forEach((paper) => {
      window.ScholarSearchOrder.sourceNames(paper).forEach((source) => {
        if (!sources.includes(source)) sources.push(source);
      });
    });
    sourceFilter.replaceChildren();
    const all = document.createElement("option");
    all.value = "";
    // The static "All sources" option is translated server-side; the
    // per-source options are corpus proper nouns and stay as-is.
    all.textContent = allLabel;
    sourceFilter.appendChild(all);
    sources.forEach((source) => {
      const option = document.createElement("option");
      option.value = source;
      option.textContent = source;
      sourceFilter.appendChild(option);
    });
    sourceFilter.value = sources.includes(current) ? current : "";
  }

  function syncSelectAll() {
    const papers = selectedPapers();
    [saveSelectedBtn, enrichSelectedBtn, openUrlsBtn, exportBibtexBtn, downloadPdfsBtn]
      .forEach((button) => {
        if (button) button.disabled = bulkBusy || papers.length === 0;
      });
    const graphButton = document.getElementById("searchGraphSelected");
    const seedCount = selectedGraphDois().length;
    if (graphButton) {
      graphButton.disabled = bulkBusy || seedCount === 0 || seedCount > GRAPH_SEED_LIMIT;
    }
    if (seedCount > GRAPH_SEED_LIMIT) {
      graphSelectionError = true;
      if (bulkStatus) bulkStatus.textContent = scholarT("Select at most %(n)s distinct DOIs for one graph.", { n: GRAPH_SEED_LIMIT });
    } else if (graphSelectionError) {
      graphSelectionError = false;
      if (bulkStatus) bulkStatus.textContent = "";
    }
    if (!selectAll) return;
    const visible = viewPapers().map(({ paper, index }) =>
      paperKey(paper, index),
    );
    selectAll.checked =
      visible.length > 0 && visible.every((key) => selected.has(key));
  }

  // Slice 3: abstract length follows the header toggle (default truncated,
  // the pre-slice rendering, so nothing changes until the user flips it).
  function abstractText(full) {
    if (abstractFull || full.length <= ABSTRACT_TRUNCATE_AT) return full;
    return `${full.slice(0, ABSTRACT_TRUNCATE_AT)}...`;
  }

  function applyAbstractMode() {
    document.querySelectorAll(".search-result__abstract").forEach((el) => {
      el.textContent = abstractText(el.dataset.full || "");
    });
    if (abstractToggle) {
      abstractToggle.textContent = abstractFull
        ? scholarT("Abstract: full")
        : scholarT("Abstract: truncated");
      abstractToggle.dataset.mode = abstractFull ? "full" : "truncated";
    }
  }

  // Slice 3: client-side BibTeX for the checked rows (hub parity: generated
  // in-browser, Blob download, no backend round-trip).
  function bibtexEscape(value) {
    return String(value || "")
      .replace(/\\/g, "\\\\")
      .replace(/([{}])/g, "\\$1");
  }

  function bibtexAuthors(paper) {
    const authors = paper.authors || [];
    return authors
      .map((a) => (typeof a === "string" ? a : a.name || ""))
      .filter((name) => name)
      .join(" and ");
  }

  function bibtexKey(paper) {
    const first = (paper.authors || [])
      .map((a) => (typeof a === "string" ? a : a.name || ""))
      .find((name) => name);
    const last = first ? first.trim().split(/\s+/).pop() : "unknown";
    const year = paper.year || "nodate";
    const word = (paper.title || "untitled").trim().split(/\s+/)[0] || "untitled";
    return `${last}${year}${word}`.replace(/[^A-Za-z0-9]/g, "");
  }

  function bibtexEntry(paper) {
    const fields = [
      `  title = {${bibtexEscape(paper.title || "Untitled")}}`,
      `  author = {${bibtexEscape(bibtexAuthors(paper))}}`,
    ];
    if (paper.year) fields.push(`  year = {${bibtexEscape(paper.year)}}`);
    if (paper.journal) fields.push(`  journal = {${bibtexEscape(paper.journal)}}`);
    if (paper.doi) fields.push(`  doi = {${bibtexEscape(paper.doi)}}`);
    if (paper.abstract) fields.push(`  abstract = {${bibtexEscape(paper.abstract)}}`);
    return `@article{${bibtexKey(paper)},\n${fields.join(",\n")}\n}`;
  }

  function selectedBibtex() {
    return selectedPapers().map(bibtexEntry).join("\n\n");
  }

  // Old-direct U4: RIS + EndNote join the selected-papers Blob path.
  // Shapes mirror hub citation_formats (to_ris / to_endnote): envelope
  // tags, one AU/%A line per author, optional fields only when present,
  // abstract capped at 1000 chars. Client rows carry authors[]/title/
  // journal/year/doi/url/abstract; anything absent is skipped, never
  // rendered as "undefined".
  function citeAuthors(paper) {
    return (paper.authors || [])
      .map((a) => (typeof a === "string" ? a : a.name || ""))
      .map((name) => name.trim())
      .filter((name) => name);
  }

  function citeAbstract(paper) {
    const text = String(paper.abstract || "").replace(/\s+/g, " ").trim();
    return text.length > 1000 ? `${text.slice(0, 1000)}...` : text;
  }

  function risEntry(paper) {
    const lines = ["TY  - JOUR"];
    if (paper.title) lines.push(`TI  - ${paper.title}`);
    citeAuthors(paper).forEach((author) => lines.push(`AU  - ${author}`));
    if (paper.journal) lines.push(`JO  - ${paper.journal}`);
    if (paper.year) lines.push(`PY  - ${paper.year}`);
    if (paper.doi) lines.push(`DO  - ${paper.doi}`);
    if (paper.url) lines.push(`UR  - ${paper.url}`);
    const abstract = citeAbstract(paper);
    if (abstract) lines.push(`AB  - ${abstract}`);
    lines.push("ER  - ");
    return lines.join("\n");
  }

  function endnoteEntry(paper) {
    const lines = ["%0 Journal Article"];
    if (paper.title) lines.push(`%T ${paper.title}`);
    citeAuthors(paper).forEach((author) => lines.push(`%A ${author}`));
    if (paper.journal) lines.push(`%J ${paper.journal}`);
    if (paper.year) lines.push(`%D ${paper.year}`);
    if (paper.doi) lines.push(`%R ${paper.doi}`);
    if (paper.url) lines.push(`%U ${paper.url}`);
    const abstract = citeAbstract(paper);
    if (abstract) lines.push(`%X ${abstract}`);
    return lines.join("\n");
  }

  function selectedCitation(format) {
    const entries = {
      bibtex: bibtexEntry,
      ris: risEntry,
      endnote: endnoteEntry,
    }[format] || bibtexEntry;
    return selectedPapers().map(entries).join("\n\n");
  }

  function selectedCitationExt(format) {
    return { bibtex: "bib", ris: "ris", endnote: "enw" }[format] || "bib";
  }

  function openSelectedUrls() {
    const papers = selectedPapers();
    if (!papers.length) {
      if (bulkStatus) bulkStatus.textContent = scholarT("Select results first.");
      return;
    }
    const urls = papers
      .filter((paper) => paper.doi)
      .map((paper) => `https://doi.org/${paper.doi}`);
    if (!urls.length) {
      if (bulkStatus) bulkStatus.textContent = scholarT("No DOI links in selection.");
      return;
    }
    // Direct click handler: one window.open per URL keeps the popup
    // blocker satisfied the same way hub's toolbar button does.
    urls.forEach((url) => window.open(url, "_blank", "noopener"));
    if (bulkStatus) bulkStatus.textContent = "";
  }

  function downloadSelectedBibtex() {
    const papers = selectedPapers();
    if (!papers.length) {
      if (bulkStatus) bulkStatus.textContent = scholarT("Select results first.");
      return;
    }
    // Old-direct U4: the format choice rides the same Blob path (hub
    // export_bulk_citations {format, paper_ids} shape, client-side over
    // the checked rows). Unknown values fall back to BibTeX, never fail.
    const formatSelect = document.getElementById("searchExportFormat");
    const format = (formatSelect && formatSelect.value) || "bibtex";
    const ext = selectedCitationExt(format);
    const blob = new Blob([selectedCitation(format)], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `scholar-selected-${new Date().toISOString().slice(0, 10)}.${ext}`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  }

  function renderResults(data, append = false) {
    if (append) {
      // The notes are about the whole list, not about the page just added.
      const added = data.metadata.left_out;
      data.metadata.title_lookup = lastNotes.title_lookup;
      data.metadata.left_out = added && {
        year_unknown:
          added.year_unknown + ((lastNotes.left_out || {}).year_unknown || 0),
      };
      const seen = new Set(lastPapers.map(paperKey));
      (data.results || []).forEach((paper) => {
        const key = paperKey(paper, lastPapers.length);
        if (!seen.has(key)) { lastPapers.push(paper); seen.add(key); }
      });
    } else {
      lastPapers = data.results || [];
      selected.clear();
    }
    const papers = lastPapers;
    lastNotes = data.metadata || {};
    refreshSourceOptions();
    resultsContent.replaceChildren();

    const visible = viewPapers();
    const metadata = data.metadata || {};
    if (!visible.length) {
      const empty = document.createElement("div");
      empty.className = "empty-message";
      // Operator 2026-10-26: an explicit local-corpus selection on a host
      // without that corpus is not "no match" -- say which corpus is
      // missing so the user checks more sources instead of rephrasing.
      const unavailable = metadata.sources_unavailable || [];
      empty.textContent = metadata.pagination && metadata.pagination.total > 0
        ? scholarT("No papers on the loaded pages pass these filters.")
        : unavailable.length
        ? scholarT("%(names)s unavailable on this server — check more sources to widen the search.", { names: unavailable.join(", ") })
        : scholarT("No papers matched this query.");
      resultsContent.appendChild(empty);
    } else {
      visible.forEach(({ paper, index }) =>
        resultsContent.appendChild(renderPaper(paper, index)),
      );
    }
    syncSelectAll();

    // Declutter (CCT4429): header meta is count + corpus tier only. The
    // cached flag and the search mode already have visible owners (the
    // request path and the Advanced block's source control); repeating them
    // here is the clutter the operator flagged.
    const parts = [`${papers.length} paper${papers.length === 1 ? "" : "s"}`];
    const pagination = metadata.pagination;
    if (pagination) {
      parts.push(scholarT("%(n)s Crossref source matches before filters and deduplication", { n: pagination.total.toLocaleString() }));
    } else {
      parts.push(scholarT("Bounded search; no global total"));
    }
    // READINESS: which corpus answered. The configured policy is local-first,
    // and the user (and a bug report) must be able to see when the network was
    // actually needed -- a silent fallback is indistinguishable from a local
    // hit that happened to work. An explicit Sources selection reports
    // itself plus the per-engine counts (old-direct's inline source status).
    if (metadata.source_tier === "selected") {
      parts.push(scholarT("Selected sources"));
    } else if (metadata.source_tier) {
      parts.push(
        metadata.source_tier === "primary"
          ? scholarT("Local corpus (NAS)")
          : scholarT("Online fallback"),
      );
    }
    const counts = metadata.engine_counts || {};
    const counted = Object.keys(counts);
    if (counted.length && !pagination) {
      // Per-source options are corpus proper nouns and stay as-is (same
      // convention as the source filter's dynamically built options).
      parts.push(counted.map((name) => `${name} ${counts[name]}`).join(", "));
    }
    const undated = (metadata.left_out || {}).year_unknown;
    if (undated) {
      parts.push(scholarT("%(n)s left out: year unknown", { n: undated }));
    }
    const titleLookup = metadata.title_lookup || {};
    if (titleLookup.note_template) {
      parts.push(scholarT(titleLookup.note_template, titleLookup.note_values));
    }
    stats.textContent = parts.join(" · ");
    // Details strip (operator 2026-10-22): the Databases section mirrors
    // the database side of the header meta (tier + per-source counts).
    // The count already owns the results header; the strip keeps what
    // that header deliberately omits.
    const stripSummary = document.getElementById("searchStripSummary");
    if (stripSummary) {
      const tail = parts.slice(1);
      stripSummary.textContent = tail.length ? tail.join(" · ") : parts[0];
    }
    show(results);
    if (paginationPanel) {
      paginationPanel.classList.toggle("hidden", !pagination);
      if (pagination) {
        if (paginationStatus) paginationStatus.textContent = scholarT("%(n)s papers loaded", { n: papers.length });
        if (loadMoreButton) {
          loadMoreButton.disabled = pageBusy || !pagination.has_more;
          loadMoreButton.textContent = pagination.has_more ? scholarT("Load more") : scholarT("All source pages scanned");
        }
      }
    }
  }

  async function loadMore() {
    if (!pageState || pageBusy || pageState.nextOffset == null) return;
    const requestId = searchRequestId;
    pageBusy = true;
    if (loadMoreButton) loadMoreButton.disabled = true;
    hide(errorBox);
    try {
      const params = new URLSearchParams(pageState.params);
      params.set("offset", String(pageState.nextOffset));
      const response = await fetch(`${STX_MOUNT}/api/search/page?${params}`);
      const data = await response.json();
      if (requestId !== searchRequestId) return;
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
      pageState.nextOffset = data.metadata.pagination.next_offset;
      pageBusy = false;
      renderResults(data, true);
    } catch (error) {
      if (requestId === searchRequestId) showError(`Search page failed: ${error.message}`, loadMore);
    } finally {
      if (requestId === searchRequestId) {
        pageBusy = false;
        if (loadMoreButton) loadMoreButton.disabled = pageState.nextOffset == null;
      }
    }
  }
  if (loadMoreButton) loadMoreButton.addEventListener("click", loadMore);

  function selectedPapers() {
    return lastPapers.filter((paper, index) =>
      selected.has(paperKey(paper, index)),
    );
  }

  function setBulkBusy(btn, busy) {
    bulkBusy = busy;
    syncSelectAll();
    if (btn && busy && !btn.dataset.label) {
      btn.dataset.label = btn.textContent;
      btn.textContent = scholarT("Saving…");
    } else if (btn && !busy && btn.dataset.label) {
      btn.textContent = btn.dataset.label;
      delete btn.dataset.label;
    }
  }

  async function saveSelected() {
    const papers = selectedPapers();
    if (!papers.length) {
      if (bulkStatus) bulkStatus.textContent = scholarT("Select results to save.");
      return;
    }
    setBulkBusy(saveSelectedBtn, true);
    if (bulkStatus) bulkStatus.textContent = "";
    try {
      const resp = await fetch(`${STX_MOUNT}/api/library/save-bulk`, {
        method: "POST",
        headers: csrfHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ papers: papers.map(savePayload), project: currentProject() }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || scholarT("Save failed"));
      const saved = (data.saved || []).length;
      const failed = (data.failed || []).length;
      if (bulkStatus) {
        bulkStatus.textContent = scholarT("Saved %(saved)s of %(total)s", {
          saved,
          total: saved + failed,
        });
      }
    } catch (err) {
      showError(`${scholarT("Save failed")}: ${err.message}`, saveSelected);
    } finally {
      setBulkBusy(saveSelectedBtn, false);
    }
  }

  async function enrichSelected() {
    const papers = selectedPapers().slice(0, ENRICH_LIMIT);
    if (!selectedPapers().length) {
      if (bulkStatus) bulkStatus.textContent = scholarT("Select results to save.");
      return;
    }
    setBulkBusy(enrichSelectedBtn, true);
    if (bulkStatus) bulkStatus.textContent = "";
    try {
      let enriched = 0;
      for (const paper of papers) {
        const libraryId = await saveOne(paper);
        const params = new URLSearchParams({ paper_id: libraryId });
        const resp = await fetch(`${STX_MOUNT}/api/library/enrich`, {
          method: "POST",
          headers: csrfHeaders({
            "Content-Type": "application/x-www-form-urlencoded",
          }),
          body: params.toString(),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.error || scholarT("Save failed"));
        enriched += 1;
      }
      if (bulkStatus) {
        bulkStatus.textContent = scholarT("Enriched %(done)s of %(total)s", {
          done: enriched,
          total: selectedPapers().length,
        });
      }
    } catch (err) {
      showError(`${scholarT("Save failed")}: ${err.message}`, enrichSelected);
    } finally {
      setBulkBusy(enrichSelectedBtn, false);
    }
  }

  const sortButtons = document.querySelectorAll("[data-search-sort]");
  function syncSortButtons() {
    sortButtons.forEach((button) => {
      const direction = window.ScholarSearchOrder.direction(sortSelect.value, button.dataset.searchSort);
      button.setAttribute("aria-pressed", String(direction !== "none"));
      button.dataset.direction = direction;
      button.querySelector("[data-sort-indicator]").textContent = direction === "asc" ? "↑" : direction === "desc" ? "↓" : "↕";
      const label = button.querySelector("span").textContent;
      button.setAttribute("aria-label", `${label}: ${direction === "asc" ? button.dataset.labelAscending : direction === "desc" ? button.dataset.labelDescending : button.dataset.labelUnsorted}`);
    });
  }
  function refreshLoadedResults() {
    resultsContent.replaceChildren();
    viewPapers().forEach(({ paper, index }) => resultsContent.appendChild(renderPaper(paper, index)));
    syncSelectAll();
  }
  if (sortSelect) {
    sortSelect.addEventListener("change", () => { syncSortButtons(); refreshLoadedResults(); });
    sortButtons.forEach((button) => button.addEventListener("click", () => {
      sortSelect.value = window.ScholarSearchOrder.nextOrder(sortSelect.value, button.dataset.searchSort);
      sortSelect.dispatchEvent(new Event("change"));
    }));
    document.getElementById("searchResetSort")?.addEventListener("click", () => {
      sortSelect.value = "relevance";
      sortSelect.dispatchEvent(new Event("change"));
    });
    syncSortButtons();
  }
  document.getElementById("searchResetFilters")?.addEventListener("click", () => {
    Object.values(filterInputs).forEach((input) => { if (input) input.value = ""; });
    if (sourceFilter) sourceFilter.value = "";
    refreshLoadedResults();
  });
  if (sourceFilter) {
    sourceFilter.addEventListener("change", () => {
      resultsContent.replaceChildren();
      const visible = viewPapers();
      visible.forEach(({ paper, index }) =>
        resultsContent.appendChild(renderPaper(paper, index)),
      );
      syncSelectAll();
    });
  }
  if (selectAll) {
    selectAll.addEventListener("change", () => {
      const visible = viewPapers().map(({ paper, index }) =>
        paperKey(paper, index),
      );
      if (selectAll.checked) visible.forEach((key) => selected.add(key));
      else visible.forEach((key) => selected.delete(key));
      resultsContent.replaceChildren();
      viewPapers().forEach(({ paper, index }) =>
        resultsContent.appendChild(renderPaper(paper, index)),
      );
    });
  }
  if (saveSelectedBtn) saveSelectedBtn.addEventListener("click", saveSelected);
  if (enrichSelectedBtn) {
    enrichSelectedBtn.addEventListener("click", enrichSelected);
  }
  // Brief-05: seed the Citation Graph from checked works. One DOI builds
  // directly; several build a multi-seed network (api/graph/network/multi,
  // at most 20 seeds). Rows without a DOI are skipped.
  const graphSelectedBtn = document.getElementById("searchGraphSelected");
  function selectedGraphDois() {
    return Array.from(new Set(selectedPapers().map((paper) =>
      String(paper.doi || "").trim().replace(/^https?:\/\/(?:dx\.)?doi\.org\//i, "").replace(/^doi:\s*/i, "").toLowerCase(),
    ).filter((doi) => /^10\.\d{4,9}\/\S+$/i.test(doi))));
  }
  function graphSelected() {
    const dois = selectedGraphDois();
    if (!dois.length) {
      if (bulkStatus) bulkStatus.textContent = scholarT("Select results with a DOI first.");
      return;
    }
    if (dois.length > GRAPH_SEED_LIMIT) {
      if (bulkStatus) bulkStatus.textContent = scholarT("Select at most %(n)s distinct DOIs for one graph.", { n: GRAPH_SEED_LIMIT });
      return;
    }
    const graphTab = document.querySelector(
      '.stx-content-tabs__tab[aria-controls="tab-graph"]',
    );
    if (graphTab) graphTab.click();
    const detail = dois.length === 1 ? { doi: dois[0] } : { dois };
    document.dispatchEvent(new CustomEvent("scholar:build-graph", { detail }));
  }
  if (graphSelectedBtn) graphSelectedBtn.addEventListener("click", graphSelected);
  // Slice 11: save-then-download. Search rows are not library papers, so
  // the pill files the selection first (existing save-bulk), then fetches
  // OA PDFs for the filed ids (max 10 per the endpoint cap).
  async function downloadSelectedPdfs() {
    const papers = selectedPapers();
    if (!papers.length) {
      if (bulkStatus) bulkStatus.textContent = scholarT("Select results to save.");
      return;
    }
    if (downloadPdfsBtn) downloadPdfsBtn.disabled = true;
    if (bulkStatus) bulkStatus.textContent = "";
    try {
      const saveResp = await fetch(`${STX_MOUNT}/api/library/save-bulk`, {
        method: "POST",
        headers: csrfHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ papers: papers.map(savePayload), project: currentProject() }),
      });
      const saved = await saveResp.json();
      if (!saveResp.ok) throw new Error(saved.error || scholarT("Save failed"));
      const ids = (saved.saved || []).map((row) => row.library_id).filter((id) => id);
      if (!ids.length) throw new Error(scholarT("Save failed"));
      const dlResp = await fetch(`${STX_MOUNT}/api/library/download-pdfs`, {
        method: "POST",
        headers: csrfHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ library_ids: ids.slice(0, 10) }),
      });
      const data = await dlResp.json();
      if (!dlResp.ok) throw new Error(data.error || scholarT("Download failed"));
      const done = (data.downloaded || []).length;
      const failed = (data.failed || []).length;
      if (bulkStatus) {
        bulkStatus.textContent = scholarT("Downloaded %(done)s of %(total)s PDFs", {
          done,
          total: done + failed,
        });
      }
    } catch (err) {
      showError(`${scholarT("Download failed")}: ${err.message}`, downloadSelectedPdfs);
    } finally {
      if (downloadPdfsBtn) downloadPdfsBtn.disabled = false;
    }
  }
  if (downloadPdfsBtn) {
    downloadPdfsBtn.addEventListener("click", downloadSelectedPdfs);
  }
  // Slice 3: header tools over the checked rows (hub results-header parity).
  if (abstractToggle) {
    abstractToggle.addEventListener("click", () => {
      abstractFull = !abstractFull;
      applyAbstractMode();
    });
  }
  if (openUrlsBtn) openUrlsBtn.addEventListener("click", openSelectedUrls);
  if (exportBibtexBtn) {
    exportBibtexBtn.addEventListener("click", downloadSelectedBibtex);
  }
  document.addEventListener("keydown", (event) => {
    // Hub parity: Ctrl/Cmd+C copies selected BibTeX when no text is
    // selected. Unlike hub, keystrokes inside inputs are never hijacked --
    // copying from the query box must keep working.
    const target = event.target;
    if (
      (event.ctrlKey || event.metaKey) &&
      !event.shiftKey &&
      !event.altKey &&
      (event.key === "c" || event.key === "C")
    ) {
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.isContentEditable)
      ) {
        return;
      }
      const selection = window.getSelection();
      if (selection && selection.toString().trim().length > 0) return;
      const papers = selectedPapers();
      if (!papers.length) return;
      event.preventDefault();
      navigator.clipboard
        .writeText(selectedBibtex())
        .then(() => {
          if (bulkStatus) {
            bulkStatus.textContent =
              papers.length === 1
                ? scholarT("Copied %(n)s BibTeX entry", { n: papers.length })
                : scholarT("Copied %(n)s BibTeX entries", { n: papers.length });
          }
        })
        .catch(() => {
          if (bulkStatus) bulkStatus.textContent = scholarT("Copy failed");
        });
    }
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const query = input.value.trim();
    if (!query) {
      showError("Enter a search query.");
      return;
    }
    const requestId = ++searchRequestId;
    pageState = null;
    pageBusy = false;
    hide(paginationPanel);

    hide(errorBox);
    hide(results);
    hide(emptyState);
    show(loading);
    // Old-direct U2: reveal the queue panel in its searching state.
    if (queuePanel) queuePanel.hidden = false;
    resetQueue();
    stepperSearching();

    try {
      const params = new URLSearchParams({
        q: query,
        max_results: maxResults.value,
      });
      if (modeSelect) params.set("mode", modeSelect.value);
      if (sourcesGrid) {
        // Old-direct Sources semantics: the checked set travels as
        // ?sources=a,b,c. All (or none) checked is the tiered default --
        // omit the param so the request behaves exactly as before.
        const boxes = Array.from(
          sourcesGrid.querySelectorAll("input.source-toggle"),
        );
        const checked = boxes
          .filter((box) => box.checked)
          .map((box) => box.value);
        if (checked.length && checked.length < boxes.length) {
          params.set("sources", checked.join(","));
        }
      }
      // Slice 2: range filters travel only when set; the backend fails
      // closed (400) on malformed values and surfaces the message.
      Object.keys(filterInputs).forEach((name) => {
        const el = filterInputs[name];
        if (el && el.value.trim() !== "") params.set(name, el.value.trim());
      });
      if (noCache && noCache.checked) params.set("no_cache", "true");
      const isLocalPage = params.get("sources") === "crossref_local";
      if (isLocalPage) {
        params.set("page_size", maxResults.value);
        params.set("offset", "0");
        params.delete("max_results");
      }
      const response = await fetch(`${STX_MOUNT}/api/search${isLocalPage ? "/page" : ""}?${params}`);
      const data = await response.json();
      if (requestId !== searchRequestId) return;

      if (!response.ok) {
        showError(
          data.error || `Search failed (${response.status})`,
          () => form.requestSubmit(),
        );
        if (queuePanel) queuePanel.hidden = true;
        stepperReset();
        return;
      }
      if (isLocalPage) pageState = { params: params.toString(), nextOffset: data.metadata.pagination.next_offset };
      renderResults(data);
      if (isLocalPage) {
        if (queuePanel) queuePanel.hidden = true;
      } else {
        fillQueue(data.metadata);
      }
      stepperDone(((data && data.results) || []).length);
    } catch (err) {
      if (requestId !== searchRequestId) return;
      showError(`Search failed: ${err.message}`, () => form.requestSubmit());
      if (queuePanel) queuePanel.hidden = true;
      stepperReset();
    } finally {
      if (requestId === searchRequestId) hide(loading);
    }
  });
  syncSelectAll();
});
