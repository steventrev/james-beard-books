# James Beard Award Book Winners Index

A zero-build static GitHub Pages site indexing every James Beard Foundation **Book Award Winner** (1990–2026) with local cover thumbnails, distilled cross-year categories, summary-backed format tags, and per-column filtering and sorting.

## Columns & Controls

- **Cover:** Cached local thumbnail (507/507) with a styled initials/year fallback if ever unavailable.
- **Year:** Dropdown filter + sortable header (defaults to newest first).
- **Category:** Dropdown filter across 18 distilled 1–2 word categories (`Best Book (1990–2020)` pinned at top with gold highlight and contextual note); hover any badge for the exact original JBF award name.
- **Format:** Dropdown filter classified from book summaries (`Cookbook`, `Beverage Guide`, `History & Reference`, `Essays & Memoir`, `Visual & Photo`, `Advocacy & Issues`, `Technique Manual`).
- **Topic:** Dropdown filter across 64 concise cuisine/topic tags sorted by frequency with counts in parentheses.
- **Title / Author:** Live substring search inputs above each column + sortable headers; hover any **Title** to view its ISBN.
- **Mobile layout:** Collapses cleanly into stacked book cards with a 2-column filter grid below `768px`.

## Refreshing the Data

Requires Python 3 (standard library only — no `pip install` needed).

```powershell
# Incremental update: fetch and classify only newly added winners for a single year
python scripts/fetch_awards.py --only-new --year 2027

# Full refresh: fetch all JBF Book Winners, group co-authors, cache covers & descriptions locally
python scripts/fetch_awards.py

# Rebuild data/books.json after updating data/formats.json (no network calls)
python scripts/fetch_awards.py --merge-only
```

Optional: set `GOOGLE_BOOKS_API_KEY` in your local environment to enable Google Books fallback for missing covers or descriptions. Never commit API keys or `.env` files.

`data/books_raw.json` and `data/fetch_cache.json` are gitignored so raw third-party book blurbs stay local; only the compact `data/books.json`, `data/formats.json`, and small `assets/covers/` thumbnails are committed.

## Automatic Annual Updates (GitHub Actions)

The workflow in [`.github/workflows/update-awards.yml`](.github/workflows/update-awards.yml) automatically checks for newly announced winners **every July 1st at 12:00 UTC** (shortly after the mid-June Media Awards ceremony).

How it stays minimal and safe:
- It runs `python scripts/fetch_awards.py --only-new --year <current year>`, so it queries **only that year** from JBF's public Algolia index.
- Books already present in `data/books.json` are **skipped completely** — existing Open Library lookups, cached covers, and manual `data/formats.json` overrides are never requeried or overwritten.
- Only newly added books are fetched, classified into a **Format** and **Topic**, appended to `data/books.json`, stamped in `data/meta.json`, and committed back to the repo (if no new winners exist, nothing is committed).
- GitHub Pages automatically redeploys when the workflow pushes changes.

To manage it in GitHub:
1. Ensure **Settings → Actions → General → Workflow permissions** allows **Read and write permissions** (the workflow declares `permissions: contents: write`).
2. *(Optional)* Add a `GOOGLE_BOOKS_API_KEY` secret under **Settings → Secrets and variables → Actions** to enable Google Books fallback for missing covers or descriptions.
3. To run it manually anytime (or backfill a specific year), open the **Actions** tab, select **Update James Beard Book Winners**, and click **Run workflow**.

## Local Preview

```powershell
python -m http.server 8000
```

Then open `http://localhost:8000`.

## Hosting on GitHub Pages

1. Push this repository to GitHub.
2. Open **Settings → Pages**.
3. Under **Build and deployment**, select **Deploy from a branch**, choose your default branch (e.g. `main`), and folder **`/ (root)`**.
4. Save. The included `.nojekyll` file ensures all static files serve cleanly.

## Credits

- Award data: [James Beard Foundation Past Awards Archive](https://www.jamesbeard.org/awards/search-past-awards)
- Cover thumbnails, descriptions, and ISBNs: [Open Library](https://openlibrary.org/) and [Google Books API](https://developers.google.com/books)
- Live site: [steventrev.github.io/james-beard-books](https://steventrev.github.io/james-beard-books/)
