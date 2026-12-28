(() => {
  "use strict";

  const state = {
    books: [],
    sortKey: "year",
    sortDir: "desc",
    filters: {
      year: "",
      category: "",
      format: "",
      topic: "",
      title: "",
      author: "",
    },
  };

  const els = {
    tbody: document.getElementById("books-tbody"),
    summary: document.getElementById("results-summary"),
    lastUpdated: document.getElementById("last-updated"),
    emptyState: document.getElementById("empty-state"),
    errorState: document.getElementById("error-state"),
    bestBookNote: document.getElementById("best-book-note"),
    themeToggle: document.getElementById("theme-toggle"),
    resetBtn: document.getElementById("reset-btn"),
    filterRow: document.getElementById("filter-row"),
    mobileFilterToggle: document.getElementById("mobile-filter-toggle"),
    mobileSort: document.getElementById("mobile-sort"),
    filterYear: document.getElementById("filter-year"),
    filterCategory: document.getElementById("filter-category"),
    filterFormat: document.getElementById("filter-format"),
    filterTopic: document.getElementById("filter-topic"),
    filterTitle: document.getElementById("filter-title"),
    filterAuthor: document.getElementById("filter-author"),
    sortHeaders: Array.from(document.querySelectorAll("th.sortable")),
  };

  function makeInitials(title) {
    const words = String(title || "")
      .replace(/[^a-zA-Z0-9\s]/g, " ")
      .trim()
      .split(/\s+/)
      .filter((w) => w && !["the", "a", "an", "of", "and"].includes(w.toLowerCase()));
    if (!words.length) return "JB";
    return words
      .slice(0, 2)
      .map((w) => w[0].toUpperCase())
      .join("");
  }

  function buildCoverPlaceholder(book) {
    const box = document.createElement("div");
    box.className = "cover-placeholder";
    box.setAttribute("aria-label", `No cover available for ${book.title}`);

    const initials = document.createElement("span");
    initials.className = "cover-placeholder-initials";
    initials.textContent = makeInitials(book.title);

    const yr = document.createElement("span");
    yr.className = "cover-placeholder-year";
    yr.textContent = String(book.year || "");

    box.append(initials, yr);
    return box;
  }

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text);
    }
    return new Promise((resolve, reject) => {
      try {
        const ta = document.createElement("textarea");
        ta.value = text;
        ta.setAttribute("readonly", "");
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        ta.remove();
        resolve();
      } catch (err) {
        reject(err);
      }
    });
  }

  function showCopiedBadge(cell, isbn) {
    const existing = cell.querySelector(".copied-badge");
    if (existing) existing.remove();
    const badge = document.createElement("span");
    badge.className = "copied-badge";
    badge.setAttribute("role", "status");
    badge.textContent = `Copied ${isbn}`;
    cell.appendChild(badge);
    window.setTimeout(() => badge.remove(), 1600);
  }

  const AMAZON_TAG = "steventrev03-20";

  function buildAmazonUrl(book) {
    const query = String(book.isbn || `${book.title || ""} ${book.author || ""}`).trim();
    return `https://www.amazon.com/s?k=${encodeURIComponent(query)}&i=stripbooks&tag=${AMAZON_TAG}`;
  }

  function buildRow(book) {
    const tr = document.createElement("tr");

    // Cover
    const tdCover = document.createElement("td");
    tdCover.className = "cover-cell";
    if (book.cover) {
      const img = document.createElement("img");
      img.className = "cover-thumb";
      img.src = book.cover;
      img.alt = `Cover of ${book.title}`;
      img.loading = "lazy";
      img.decoding = "async";
      img.width = 48;
      img.height = 70;
      img.addEventListener("error", () => {
        tdCover.replaceChildren(buildCoverPlaceholder(book));
      });
      tdCover.appendChild(img);
    } else {
      tdCover.appendChild(buildCoverPlaceholder(book));
    }

    // Year
    const tdYear = document.createElement("td");
    tdYear.className = "year-cell";
    tdYear.textContent = String(book.year);

    // Category (distilled pill; original JBF award name on mouseover)
    const tdCategory = document.createElement("td");
    tdCategory.className = "category-cell";
    const catPill = document.createElement("span");
    const isBestBook = book.category === "Best Book";
    catPill.className = isBestBook ? "category-pill category-pill-best" : "category-pill";
    catPill.textContent = book.category;
    if (book.award_category) {
      const tip = book.award_category === book.category
        ? `JBF Award: ${book.award_category}`
        : `Original JBF Award: ${book.award_category}`;
      catPill.title = tip;
      catPill.setAttribute("aria-label", `${book.category} (${tip})`);
    }
    tdCategory.appendChild(catPill);

    // Format (summary-backed LLM label)
    const tdFormat = document.createElement("td");
    tdFormat.className = "format-cell";
    if (book.format) {
      const fmtPill = document.createElement("span");
      fmtPill.className = "format-pill";
      fmtPill.textContent = book.format;
      tdFormat.appendChild(fmtPill);
    } else {
      const empty = document.createElement("span");
      empty.className = "format-empty";
      empty.textContent = "—";
      tdFormat.appendChild(empty);
    }

    // Topic (summary-backed concise cuisine/subject tag)
    const tdTopic = document.createElement("td");
    tdTopic.className = "topic-cell";
    if (book.topic) {
      const topicPill = document.createElement("span");
      topicPill.className = "topic-pill";
      topicPill.textContent = book.topic;
      tdTopic.appendChild(topicPill);
    } else {
      const empty = document.createElement("span");
      empty.className = "format-empty";
      empty.textContent = "—";
      tdTopic.appendChild(empty);
    }

    // Title (hover shows ISBN on desktop; tap/click copies ISBN without blocking future links)
    const tdTitle = document.createElement("td");
    tdTitle.className = "title-cell";
    tdTitle.textContent = book.title;
    if (book.isbn) {
      tdTitle.title = `ISBN: ${book.isbn} (click to copy)`;
      tdTitle.classList.add("title-copyable");
      tdTitle.addEventListener("click", (e) => {
        if (e.target.closest("a")) return;
        copyText(book.isbn)
          .then(() => showCopiedBadge(tdTitle, book.isbn))
          .catch(() => {});
      });
    }

    // URL (Amazon search by ISBN with Associates tag)
    const tdLink = document.createElement("td");
    tdLink.className = "link-cell";
    const amazonLink = document.createElement("a");
    amazonLink.className = "amazon-link";
    amazonLink.href = buildAmazonUrl(book);
    amazonLink.target = "_blank";
    amazonLink.rel = "noopener noreferrer sponsored";
    amazonLink.textContent = "Amazon";
    amazonLink.setAttribute("aria-label", `View ${book.title} on Amazon`);
    tdLink.appendChild(amazonLink);

    // Author
    const tdAuthor = document.createElement("td");
    tdAuthor.className = "author-cell";
    tdAuthor.textContent = book.author || "—";

    tr.append(tdCover, tdYear, tdCategory, tdFormat, tdTopic, tdTitle, tdLink, tdAuthor);
    return tr;
  }

  function populateSelect(selectEl, values, labelFn) {
    const firstOption = selectEl.options[0];
    selectEl.replaceChildren(firstOption);
    for (const val of values) {
      const opt = document.createElement("option");
      opt.value = String(val);
      opt.textContent = labelFn ? labelFn(val) : String(val);
      selectEl.appendChild(opt);
    }
  }

  function compareBooks(a, b) {
    const { sortKey, sortDir } = state;
    const dir = sortDir === "asc" ? 1 : -1;

    if (sortKey === "year") {
      if (a.year !== b.year) return (a.year - b.year) * dir;
      return a.title.localeCompare(b.title);
    }

    const va = String(a[sortKey] || "");
    const vb = String(b[sortKey] || "");
    const cmp = va.localeCompare(vb, undefined, { sensitivity: "base" });
    if (cmp !== 0) return cmp * dir;
    if (a.year !== b.year) return b.year - a.year;
    return a.title.localeCompare(b.title);
  }

  function getFilteredBooks() {
    const fYear = state.filters.year;
    const fCat = state.filters.category;
    const fFmt = state.filters.format;
    const fTopic = state.filters.topic;
    const fTitle = state.filters.title.trim().toLowerCase();
    const fAuthor = state.filters.author.trim().toLowerCase();

    return state.books
      .filter((book) => {
        if (fYear && String(book.year) !== fYear) return false;
        if (fCat && book.category !== fCat) return false;
        if (fFmt && (book.format || "") !== fFmt) return false;
        if (fTopic && (book.topic || "") !== fTopic) return false;
        if (fTitle && !book.title.toLowerCase().includes(fTitle)) return false;
        if (fAuthor && !(book.author || "").toLowerCase().includes(fAuthor)) return false;
        return true;
      })
      .sort(compareBooks);
  }

  function updateSortHeaders() {
    for (const th of els.sortHeaders) {
      const key = th.dataset.sort;
      const indicator = th.querySelector(".sort-indicator");
      if (key === state.sortKey) {
        th.setAttribute("aria-sort", state.sortDir === "asc" ? "ascending" : "descending");
        if (indicator) indicator.textContent = state.sortDir === "asc" ? "▲" : "▼";
      } else {
        th.setAttribute("aria-sort", "none");
        if (indicator) indicator.textContent = "";
      }
    }
    if (els.mobileSort) {
      const value = `${state.sortKey}:${state.sortDir}`;
      const hasOption = Array.from(els.mobileSort.options).some((opt) => opt.value === value);
      if (hasOption) els.mobileSort.value = value;
    }
  }

  function updateMobileFilterButton() {
    if (!els.mobileFilterToggle) return;
    const activeCount = Object.values(state.filters).filter((v) => String(v || "").trim() !== "").length;
    els.mobileFilterToggle.textContent = activeCount > 0 ? `Filters (${activeCount})` : "Filters";
    els.mobileFilterToggle.classList.toggle("has-active-filters", activeCount > 0);
  }

  function render() {
    const rows = getFilteredBooks();
    const frag = document.createDocumentFragment();
    for (const book of rows) {
      frag.appendChild(buildRow(book));
    }
    els.tbody.replaceChildren(frag);

    const total = state.books.length;
    els.summary.textContent = "";
    const lead = document.createTextNode("Showing ");
    const strongShown = document.createElement("strong");
    strongShown.textContent = String(rows.length);
    const mid = document.createTextNode(" of ");
    const strongTotal = document.createElement("strong");
    strongTotal.textContent = String(total);
    const tail = document.createTextNode(total === 1 ? " winning book" : " winning books");
    els.summary.append(lead, strongShown, mid, strongTotal, tail);

    els.emptyState.classList.toggle("hidden", rows.length > 0 || total === 0);
    if (els.bestBookNote) {
      els.bestBookNote.classList.toggle("hidden", state.filters.category !== "Best Book");
    }
    updateSortHeaders();
    updateMobileFilterButton();
  }

  function bindEvents() {
    els.filterYear.addEventListener("change", () => {
      state.filters.year = els.filterYear.value;
      render();
    });
    els.filterCategory.addEventListener("change", () => {
      state.filters.category = els.filterCategory.value;
      render();
    });
    els.filterFormat.addEventListener("change", () => {
      state.filters.format = els.filterFormat.value;
      render();
    });
    els.filterTopic.addEventListener("change", () => {
      state.filters.topic = els.filterTopic.value;
      render();
    });
    els.filterTitle.addEventListener("input", () => {
      state.filters.title = els.filterTitle.value;
      render();
    });
    els.filterAuthor.addEventListener("input", () => {
      state.filters.author = els.filterAuthor.value;
      render();
    });

    if (els.mobileFilterToggle && els.filterRow) {
      els.mobileFilterToggle.addEventListener("click", () => {
        const isOpen = els.filterRow.classList.toggle("is-open");
        els.mobileFilterToggle.setAttribute("aria-expanded", String(isOpen));
      });
    }

    if (els.mobileSort) {
      els.mobileSort.addEventListener("change", () => {
        const [key, dir] = els.mobileSort.value.split(":");
        if (key && (dir === "asc" || dir === "desc")) {
          state.sortKey = key;
          state.sortDir = dir;
          render();
        }
      });
    }

    els.resetBtn.addEventListener("click", () => {
      state.filters = { year: "", category: "", format: "", topic: "", title: "", author: "" };
      state.sortKey = "year";
      state.sortDir = "desc";
      els.filterYear.value = "";
      els.filterCategory.value = "";
      els.filterFormat.value = "";
      els.filterTopic.value = "";
      els.filterTitle.value = "";
      els.filterAuthor.value = "";
      render();
    });

    for (const th of els.sortHeaders) {
      const btn = th.querySelector(".sort-btn");
      if (!btn) continue;
      btn.addEventListener("click", () => {
        const key = th.dataset.sort;
        if (state.sortKey === key) {
          state.sortDir = state.sortDir === "asc" ? "desc" : "asc";
        } else {
          state.sortKey = key;
          state.sortDir = key === "year" ? "desc" : "asc";
        }
        render();
      });
    }
  }

  function formatIsoDate(iso) {
    const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso || "").trim());
    if (!match) return "";
    return `${match[2]}/${match[3]}/${match[1]}`;
  }

  async function loadMeta() {
    if (!els.lastUpdated) return;
    try {
      const resp = await fetch("data/meta.json");
      if (!resp.ok) return;
      const meta = await resp.json();
      const formatted = formatIsoDate(meta && meta.last_updated);
      if (formatted) els.lastUpdated.textContent = formatted;
    } catch {
      // Keep fallback date rendered in HTML.
    }
  }

  function applyTheme(theme) {
    const next = theme === "light" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem("jbf-theme", next);
    } catch {
      // Ignore storage errors in restricted browsing modes.
    }
    if (els.themeToggle) {
      const isDark = next === "dark";
      els.themeToggle.textContent = isDark ? "Light mode" : "Dark mode";
      els.themeToggle.setAttribute(
        "aria-label",
        isDark ? "Switch to light mode" : "Switch to dark mode"
      );
    }
  }

  function initTheme() {
    const current = document.documentElement.dataset.theme === "light" ? "light" : "dark";
    applyTheme(current);
    if (els.themeToggle) {
      els.themeToggle.addEventListener("click", () => {
        const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
        applyTheme(next);
      });
    }
  }

  async function init() {
    initTheme();
    bindEvents();
    loadMeta();
    try {
      const resp = await fetch("data/books.json");
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const books = await resp.json();
      if (!Array.isArray(books)) throw new Error("Unexpected data format");

      state.books = books;
      const years = Array.from(new Set(books.map((b) => b.year))).sort((a, b) => b - a);
      const categories = Array.from(new Set(books.map((b) => b.category))).sort((a, b) => {
        if (a === "Best Book") return -1;
        if (b === "Best Book") return 1;
        return a.localeCompare(b);
      });
      const formats = Array.from(new Set(books.map((b) => b.format).filter(Boolean))).sort((a, b) =>
        a.localeCompare(b)
      );
      const topicCounts = new Map();
      for (const b of books) {
        if (!b.topic) continue;
        topicCounts.set(b.topic, (topicCounts.get(b.topic) || 0) + 1);
      }
      const topics = Array.from(topicCounts.keys()).sort((a, b) => {
        const diff = topicCounts.get(b) - topicCounts.get(a);
        return diff !== 0 ? diff : a.localeCompare(b);
      });

      populateSelect(els.filterYear, years);
      populateSelect(els.filterCategory, categories, (cat) =>
        cat === "Best Book" ? "Best Book (1990–2020)" : cat
      );
      populateSelect(els.filterFormat, formats);
      populateSelect(els.filterTopic, topics, (topic) => `${topic} (${topicCounts.get(topic)})`);

      render();
    } catch (err) {
      console.error("Failed to load data/books.json:", err);
      els.summary.textContent = "Unable to load data.";
      els.errorState.classList.remove("hidden");
    }
  }

  init();
})();
