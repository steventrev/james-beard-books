# James Beard Award Book Winners Index (GitHub Pages)

## Goal and Problem

Build a fast, searchable GitHub Pages site indexing every James Beard Foundation Book Award **Winner** (currently 657 raw records spanning **1990–2026**).

Live inspection of `https://www.jamesbeard.org/awards/search-past-awards` showed:
- The site is backed by a public read-only Algolia search index (`JBFORG_Awards`, app ID `KG14YQNXY6`).
- Filtering by `parentCategory: "Book"` and `status: "Winner"` returns structured fields: `_id`, `year`, `category`, `book` (title), `name` (author/recipient), and `publisher` (nullable).
- **No book cover image URLs exist in the JBF index**, so covers must be sourced externally and cached locally for reliability.

## Decisions Made

1. **Cover sourcing & caching:** Fetch cover thumbnails via **Open Library** first with **Google Books** fallback (using an optional `GOOGLE_BOOKS_API_KEY` env var if set, since unauthenticated Google Books hit `HTTP 429` during live testing), and save small thumbnails locally in `assets/covers/`. Any book without a match gets a clean styled CSS/SVG placeholder displaying the title/year.
   - *Rejected:* Hotlinking external URLs (can break or rate-limit over time); Open Library only (lower match rate for older/specialty cookbooks).
2. **Row grouping & columns:** Group co-authors onto **one row per book** (keyed by year + category + normalized title). Display 6 columns: **Cover**, **Year**, **Category** (distilled 1–2 word label, with original JBF category shown in muted subtext), **Format** (summary-backed classification), **Title**, and **Author**.
   - *Rejected:* Including Publisher (often null in JBF data and adds width); omitting Author (useful for search and attribution); separate rows per co-author (clutters book index).
3. **Distilled JBF Categories (18 crisp 1–2 word labels):** Map all 84 historical JBF `category` strings into clean cross-year buckets while preserving the original JBF wording as subtext:
   - `International` (International, Italian, Asian, Asian Cooking, European, Mediterranean, Food of the Mediterranean)
   - `Beverages` (Beverage, Beverage with/without Recipes, Wine & Spirits)
   - `American` (American, American Cooking, American Regional, Americana, Regional American, U.S. Foodways, US Foodways, Food of The Americas, Cooking of the Americas)
   - `Photography` (Photography, Best Food Photography, Visuals)
   - `Best Book` (Cookbook of the Year, Book of the Year)
   - `Hall of Fame` (Cookbook Hall of Fame, Book Hall of Fame)
   - `General` (General, General Cooking, General Interest, General/Cooking for Everyday, Every Day Cooking, Convenience, Quick & Easy)
   - `Single Subject` (Single Subject)
   - `Baking` (Baking, Baking & Desserts, Baking and Desserts, Bread)
   - `Writing` (Writing, Writing on Food, Writing and Literature, Writing and Reference, Literary Writing, Literary Writing About Food, Wine & Spirits, Nonfiction)
   - `Health` (Healthy Focus, Focus on Health, Health and Special Diets, Health, Health and Diet, Healthier Living, Light & Healthy, Special Diet)
   - `Professional` (Cooking from a Professional point of view, Restaurant and Professional, Professional and Restaurant, Chefs and Restaurants)
   - `Reference` (Reference, Reference and Scholarship, Reference, History, and Scholarship, References & Resources, Technical & Reference, Food Reference & Technique, Reference and Writings on Food)
   - `Vegetables` (Vegetable-Focused Cooking, Vegetable Focused and Vegetarian, Vegetable Cooking, Vegetables and Vegetarian, Vegetarian, Vegetarian/Healthy Focus, Fruits & Vegetables, Fruits, Vegetables & Grains)
   - `Entertaining` (Entertaining, Entertaining & Special Occasions, Special Occasions)
   - `Food Issues` (Food Issues and Advocacy)
   - `Techniques` (Techniques, Tools & Techniques, Special Methods, Accent on Flavors)
   - `Emerging Voice` (Emerging Voice, Emerging Voice - Book, Emerging Voice Award)
4. **Summary-backed LLM `Format` column:** During data fetching, also pull real book **descriptions/summaries** from Open Library Works API (`/works/<key>.json`, plus optional Google Books fallback). Store classified formats in a separate `data/formats.json` keyed by book ID so re-runs never overwrite them. Classify using a small controlled vocabulary: `Cookbook`, `Beverage Guide`, `History & Reference`, `Essays & Memoir`, `Visual & Photo`, `Advocacy & Issues`, `Technique Manual` (plus a source flag recording whether it used a real `summary` vs. `category_fallback` when no online summary exists).
5. **Per-column filter & sort controls:** Place **dropdowns** above **Year**, **Category**, and **Format**, **text search boxes** above **Title** and **Author**, clickable **sortable headers**, and a single **Reset** button with a live match count.
   - *Rejected:* Hybrid searchable dropdowns + grid view toggle (adds UI complexity not needed for v1); text-only boxes for Year/Category/Format (harder to browse exact values).
6. **Stack & refresh workflow:** Zero-build **static HTML/CSS/JS** served directly by GitHub Pages (from repo root) plus a local Python script (`scripts/fetch_awards.py`) to fetch JBF winners, deduplicate co-authors, download/cache cover thumbnails and descriptions, merge `data/formats.json`, and write `data/books.json`.
   - *Rejected:* JS framework build pipeline (unnecessary for ~600 static rows); GitHub Action automation (deferred; easy to add later if desired).

## Scope and Non-Goals

### In scope (v1)
- `scripts/fetch_awards.py`: Pulls all `Book` + `Winner` records from JBF's public Algolia index, groups co-authors, maps each raw `category` to one of the 18 distilled 1–2 word categories, fetches and caches small cover thumbnails locally (`assets/covers/<slug>.jpg`), pulls real book descriptions from Open Library Works API (plus optional Google Books fallback when `GOOGLE_BOOKS_API_KEY` is set), writes `data/books_raw.json` (with summaries for classification), merges `data/formats.json`, and writes final `data/books.json` + a summary report of matched/missing covers and descriptions.
- `data/formats.json`: Summary-backed LLM format classification keyed by book ID (`Cookbook`, `Beverage Guide`, `History & Reference`, `Essays & Memoir`, `Visual & Photo`, `Advocacy & Issues`, `Technique Manual`) plus source flag (`summary` vs. `category_fallback`).
- Static GitHub Pages site (`index.html`, `styles.css`, `app.js`, `.nojekyll`):
  - Clean, editorial, responsive table layout with lazy-loaded cover thumbnails (`loading="lazy"`) and clean fallback covers.
  - 6 columns: **Cover**, **Year**, **Category** (distilled + muted original JBF award name), **Format**, **Title**, and **Author**.
  - Per-column controls: **Year**, **Category**, and **Format** dropdowns; **Title** and **Author** text search inputs; and a Reset button.
  - Sortable headers for Year (default descending), Category, Format, Title, and Author.
  - Live result count (e.g., `Showing 18 of 600 books`).
- `README.md`: Short instructions for running the refresh script and enabling GitHub Pages.

### Out of scope (v1 / non-goals)
- Nominees, semifinalists, or non-Book award categories (Restaurant & Chef, Journalism, Broadcast Media, etc.).
- Live client-side API calls to Algolia, Open Library, or Google Books (everything is static/pre-fetched).
- Card-grid toggle view, pagination (600 rows render smoothly with lazy-loaded images), or user accounts/bookmarks.
- Scheduled GitHub Actions auto-refresh (can be added later).

## Seam / Test Plan

1. **Data extraction & deduplication check:**
   - Run `scripts/fetch_awards.py` and verify it queries all pages of `JBFORG_Awards` with `parentCategory:Book` and `status:Winner`.
   - Confirm raw count matches Algolia `nbHits` (657 as of Dec 2026) and verify grouped book count, zero empty titles/years/categories, and spot-check co-authored books (e.g., combined author string, no lost records).
   - Verify cover hit rate and confirm every `cover` path referenced in `data/books.json` exists on disk under `assets/covers/` and is a valid non-empty image (not an HTML error page or Open Library 1x1 blank pixel).
2. **Site behavior checks (automated / local server probe):**
   - Serve the directory locally via Python `http.server` and verify HTTP 200 for `index.html`, `styles.css`, `app.js`, `data/books.json`, and sample cover images.
   - Verify JS syntax check (`node --check app.js` if Node is available).
3. **Manual GUI / data QC (for user or browser once Chrome debugging is enabled):**
   - Open the site and check Year dropdown, Category dropdown, Title search, Author search, combined filters, sorting on every column, Reset button, and mobile/narrow viewport layout.
   - Spot-check a few book covers visually to catch any mismatched editions/wrong covers from Open Library or Google Books (easy to fix with a manual override map in `scripts/` if any appear).

## Open Items

- **All-caps / inconsistent author or title casing** in older/2026 JBF records (e.g., `BHAVYA PANSARI`). Decide during build whether to leave source strings untouched or apply a small conservative normalization rule.
- **Cover mismatch overrides:** After the first fetch, add a small optional `data/cover_overrides.json` only if spot-checking surfaces bad matches.
- **GitHub repository setup:** Confirm target GitHub repo / Pages branch after the local site is ready.

## Planned Layout & Slices

1. **Slice 1 — Data & Cover Pipeline (`scripts/fetch_awards.py`):** Fetch all Book Winners from Algolia, group co-authors, fetch/validate/save thumbnails to `assets/covers/`, output `data/books.json`.
2. **Slice 2 — Static Frontend (`index.html`, `styles.css`, `app.js`, `.nojekyll`, `README.md`):** Build the responsive table, per-column dropdown/search controls, sorting, Reset, match counter, and styled cover placeholders.
3. **Slice 3 — Verification:** Validate JSON integrity, local cover files, zero 404s, JS syntax, and summarize cover match rate + any missing titles.
