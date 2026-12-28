# James Beard Award Book Winners Index

A fast, searchable index of every **James Beard Foundation (JBF) Book Award Winner** (1990–present) — built because navigating the official JBF past awards archive is slow, splits co-authors across duplicate rows, renames categories across decades, and omits book covers.

**Live site:** [steventrev.github.io/james-beard-books](https://steventrev.github.io/james-beard-books/)

## What's Inside

- **Zero-build static site** (`index.html`, `styles.css`, `app.js`, `.nojekyll`) hosted on GitHub Pages.
- **Columns & filters:** locally cached cover thumbnails, **Year** dropdown, **Category** dropdown (distilled cross-year labels with original JBF names on hover; `Best Book (1990–2020)` pinned at top with a note), **Format** dropdown (classified from book summaries), **Topic** dropdown (concise cuisine/topic tags sorted by count), and **Title / Author** search boxes.
- **Quality-of-life:** dark mode default with a **Light / Dark** toggle (`localStorage`), tap/click any **Title** box to copy its ISBN (future title links remain unaffected), sortable headers, single-line category/format/topic pills, and a stacked mobile card layout (`<= 768px`) with collapsible filters and a mobile sort dropdown.

## Updating Data

Requires Python 3 (standard library only).

```powershell
# Incremental: fetch and classify only newly announced winners for one year
python scripts/fetch_awards.py --only-new --year 2027

# Full refresh: refetch all JBF winners, co-author grouping, covers, descriptions, and ISBNs
python scripts/fetch_awards.py
```

Set `GOOGLE_BOOKS_API_KEY` locally (or as a GitHub Actions secret) to enable Google Books fallback alongside Open Library.

## Automatic Annual Updates

[`.github/workflows/update-awards.yml`](.github/workflows/update-awards.yml) runs every **July 1st at 12:00 UTC** (after the mid-June Media Awards ceremony) using `python scripts/fetch_awards.py --only-new --year <current year>`:

- Queries only that year from JBF's public Algolia index and skips all existing books.
- Fetches covers, descriptions, and ISBNs only for new winners, assigns **Format** and **Topic**, stamps `data/meta.json`, and commits updates back to `main` (redeploying Pages automatically).
- Can be triggered manually from the **Actions** tab with an optional `year` input.

## Credits

Award data from the [James Beard Foundation Past Awards Archive](https://www.jamesbeard.org/awards/search-past-awards). Covers, descriptions, and ISBNs via [Open Library](https://openlibrary.org/) and [Google Books API](https://developers.google.com/books).

Built with AI assistance (Gemini Helium).
