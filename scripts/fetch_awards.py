#!/usr/bin/env python3
"""Fetch James Beard Foundation Book Award winners, covers, and descriptions.

Outputs:
  - assets/covers/<id>.jpg|png|webp   Local small cover thumbnails
  - data/fetch_cache.json             Gitignored Open Library / Google Books lookup cache
  - data/books_raw.json               Gitignored records including descriptions for format tagging
  - data/books.json                   Compact public dataset consumed by the GitHub Pages site

Uses only the Python standard library. Set GOOGLE_BOOKS_API_KEY in your environment
to enable Google Books fallback when Open Library has no cover or description.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
COVERS_DIR = ROOT / "assets" / "covers"
RAW_PATH = DATA_DIR / "books_raw.json"
CACHE_PATH = DATA_DIR / "fetch_cache.json"
FORMATS_PATH = DATA_DIR / "formats.json"
OUTPUT_PATH = DATA_DIR / "books.json"
META_PATH = DATA_DIR / "meta.json"

# Public read-only Algolia search key embedded in jamesbeard.org's frontend bundle.
ALGOLIA_APP_ID = "KG14YQNXY6"
ALGOLIA_API_KEY = "50409b5e385fb9d7f0d4dea2f5a83e04"
ALGOLIA_INDEX = "JBFORG_Awards"
ALGOLIA_URL = f"https://{ALGOLIA_APP_ID}-dsn.algolia.net/1/indexes/{ALGOLIA_INDEX}/query"

USER_AGENT = "JamesBeardBooksIndex/1.0 (https://github.com/)"

# Canonical 1-2 word category mapping covering all 84 historical JBF Book Award categories.
CATEGORY_MAP: dict[str, str] = {
    # Book of the Year
    "Cookbook of the Year": "Best Book",
    "Book of the Year": "Best Book",
    # Hall of Fame
    "Cookbook Hall of Fame": "Hall of Fame",
    "Book Hall of Fame": "Hall of Fame",
    # American & U.S. Foodways
    "American": "American",
    "American Cooking": "American",
    "American Regional": "American",
    "Americana": "American",
    "Regional American": "American",
    "U.S. Foodways": "American",
    "US Foodways": "American",
    "Food of The Americas": "American",
    "Cooking of the Americas": "American",
    # International & Regional
    "International": "International",
    "Italian": "International",
    "Asian": "International",
    "Asian Cooking": "International",
    "European": "International",
    "Mediterranean": "International",
    "Food of the Mediterranean": "International",
    # Baking & Bread
    "Baking": "Baking",
    "Baking & Desserts": "Baking",
    "Baking and Desserts": "Baking",
    "Bread": "Baking",
    # Beverages
    "Beverage": "Beverages",
    "Beverage with Recipes": "Beverages",
    "Beverage without Recipes": "Beverages",
    "Wine & Spirits": "Beverages",
    # General & Everyday
    "General": "General",
    "General Cooking": "General",
    "General Interest": "General",
    "General/Cooking for Everyday": "General",
    "Every Day Cooking": "General",
    "Convenience": "General",
    "Quick & Easy": "General",
    # Single Subject
    "Single Subject": "Single Subject",
    # Vegetables & Vegetarian
    "Fruits & Vegetables": "Vegetables",
    "Fruits, Vegetables & Grains": "Vegetables",
    "Vegetable Cooking": "Vegetables",
    "Vegetable Focused and Vegetarian": "Vegetables",
    "Vegetable-Focused Cooking": "Vegetables",
    "Vegetables and Vegetarian": "Vegetables",
    "Vegetarian": "Vegetables",
    "Vegetarian/Healthy Focus": "Vegetables",
    # Health & Special Diets
    "Focus on Health": "Health",
    "Health": "Health",
    "Health and Diet": "Health",
    "Health and Special Diets": "Health",
    "Healthier Living": "Health",
    "Healthy Focus": "Health",
    "Light & Healthy": "Health",
    "Special Diet": "Health",
    # Professional & Restaurant
    "Chefs and Restaurants": "Professional",
    "Cooking from a Professional point of view": "Professional",
    "Professional and Restaurant": "Professional",
    "Restaurant and Professional": "Professional",
    # Reference, History & Scholarship
    "Reference": "Reference",
    "Reference and Scholarship": "Reference",
    "Reference, History, and Scholarship": "Reference",
    "References & Resources": "Reference",
    "Food Reference & Technique": "Reference",
    "Technical & Reference": "Reference",
    "Reference and Writings on Food": "Reference",
    # Writing & Literature
    "Writing": "Writing",
    "Writing on Food": "Writing",
    "Writing and Literature": "Writing",
    "Writing and Reference": "Writing",
    "Literary Writing": "Writing",
    "Literary Writing About Food, Wine & Spirits": "Writing",
    "Nonfiction": "Writing",
    # Photography & Visuals
    "Best Food Photography": "Photography",
    "Photography": "Photography",
    "Visuals": "Photography",
    # Entertaining & Special Occasions
    "Entertaining": "Entertaining",
    "Entertaining & Special Occasions": "Entertaining",
    "Special Occasions": "Entertaining",
    # Food Issues & Advocacy
    "Food Issues and Advocacy": "Food Issues",
    # Techniques & Methods
    "Special Methods": "Techniques",
    "Techniques": "Techniques",
    "Tools & Techniques": "Techniques",
    "Accent on Flavors": "Techniques",
    # Emerging Voice
    "Emerging Voice": "Emerging Voice",
    "Emerging Voice - Book": "Emerging Voice",
    "Emerging Voice Award": "Emerging Voice",
}

_cache_lock = threading.Lock()


def normalize_text(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).strip()


def normalize_author_name(name: str) -> str:
    """Convert fully uppercased author names (e.g. 'BHAVYA PANSARI') to title case."""
    cleaned = normalize_text(name)
    letters = re.sub(r"[^A-Za-z]", "", cleaned)
    if len(letters) >= 4 and letters.isupper():
        return cleaned.title()
    return cleaned


def normalize_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def slugify(text: str, max_len: int = 48) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:max_len].strip("-") or "book"


def make_book_id(year: int, category: str, title: str) -> str:
    digest = hashlib.sha1(f"{year}|{category}|{title}".lower().encode("utf-8")).hexdigest()[:6]
    return f"{year}-{slugify(title, 40)}-{digest}"


def clean_title_for_search(title: str) -> str:
    # Strip subtitle after colon only for fallback queries.
    return normalize_text(title.split(":", 1)[0])


def detect_image_ext(data: bytes) -> str | None:
    if len(data) < 1500:
        return None
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def http_get_bytes(url: str, timeout: int = 20, retries: int = 2) -> bytes | None:
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            if exc.code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(1.5 * (attempt + 1))
                continue
            return None
        except Exception:
            if attempt < retries:
                time.sleep(1.0 * (attempt + 1))
                continue
            return None
    return None


def http_get_json(url: str, timeout: int = 20, retries: int = 2) -> dict[str, Any] | None:
    raw = http_get_bytes(url, timeout=timeout, retries=retries)
    if not raw:
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return None


def fetch_jbf_records(year: int | None = None) -> list[dict[str, Any]]:
    all_hits: list[dict[str, Any]] = []
    page = 0
    facet_filters = '[["parentCategory:Book"],["status:Winner"]]'
    if year is not None:
        facet_filters = f'[["parentCategory:Book"],["status:Winner"],["year:{year}"]]'
    while True:
        params = (
            f"query=&hitsPerPage=1000&page={page}"
            '&attributesToRetrieve=["_id","year","category","book","name","publisher","status","parentCategory"]'
            f"&facetFilters={facet_filters}"
        )
        body = json.dumps({"params": params}).encode("utf-8")
        req = urllib.request.Request(
            ALGOLIA_URL,
            data=body,
            headers={
                "X-Algolia-Application-Id": ALGOLIA_APP_ID,
                "X-Algolia-API-Key": ALGOLIA_API_KEY,
                "Content-Type": "application/json",
                "User-Agent": USER_AGENT,
            },
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        hits = data.get("hits", [])
        all_hits.extend(hits)
        nb_pages = data.get("nbPages", 1)
        page += 1
        if page >= nb_pages or not hits:
            break
    label = f" for {year}" if year is not None else ""
    print(f"Fetched {len(all_hits)} raw Book Winner records{label} from Algolia (nbHits={data.get('nbHits')}).")
    return all_hits


def group_books(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[int, str, str], dict[str, Any]] = {}
    unmapped_categories: Counter[str] = Counter()

    for h in hits:
        raw_year = normalize_text(str(h.get("year") or ""))
        if not raw_year.isdigit():
            continue
        year = int(raw_year)
        award_cat = normalize_text(h.get("category"))
        title = normalize_text(h.get("book"))
        author = normalize_author_name(h.get("name") or "")
        if not title or not award_cat:
            continue

        distilled = CATEGORY_MAP.get(award_cat)
        if not distilled:
            unmapped_categories[award_cat] += 1
            distilled = award_cat

        key = (year, award_cat, normalize_key(title))
        if key not in groups:
            groups[key] = {
                "id": make_book_id(year, award_cat, title),
                "year": year,
                "category": distilled,
                "award_category": award_cat,
                "title": title,
                "authors": [],
                "publisher": normalize_text(h.get("publisher")) or None,
            }
        entry = groups[key]
        if author and author.lower() not in {a.lower() for a in entry["authors"]}:
            entry["authors"].append(author)
        if not entry["publisher"] and h.get("publisher"):
            entry["publisher"] = normalize_text(h.get("publisher"))

    if unmapped_categories:
        print("WARNING: Unmapped JBF categories found:", dict(unmapped_categories), file=sys.stderr)

    books = []
    for entry in groups.values():
        authors = entry.pop("authors")
        entry["author"] = ", ".join(authors)
        books.append(entry)

    books.sort(key=lambda b: (-b["year"], b["category"], b["title"].lower()))
    print(f"Grouped into {len(books)} unique book award rows.")
    return books


def extract_description(obj: Any) -> str | None:
    if not obj:
        return None
    if isinstance(obj, str):
        return normalize_text(obj) or None
    if isinstance(obj, dict) and isinstance(obj.get("value"), str):
        return normalize_text(obj["value"]) or None
    return None


def score_ol_doc(doc: dict[str, Any], title: str, first_author: str) -> int:
    doc_title = normalize_key(doc.get("title") or "")
    target_title = normalize_key(title)
    short_title = normalize_key(clean_title_for_search(title))
    score = 0
    if doc_title == target_title:
        score += 10
    elif short_title and (doc_title == short_title or doc_title.startswith(short_title)):
        score += 6
    elif short_title and short_title in doc_title:
        score += 3
    else:
        return -1

    doc_authors = [normalize_key(a) for a in (doc.get("author_name") or [])]
    target_author = normalize_key(first_author)
    author_last = target_author.split()[-1] if target_author else ""
    if author_last and any(author_last in da for da in doc_authors):
        score += 8
    elif doc_authors:
        score -= 4

    if doc.get("cover_i"):
        score += 2
    return score


def lookup_open_library(title: str, author: str) -> dict[str, Any]:
    first_author = author.split(",", 1)[0].strip() if author else ""
    author_last = first_author.split()[-1] if first_author else ""

    queries = []
    if author_last:
        queries.append({"title": title, "author": author_last})
    queries.append({"title": title})
    short_t = clean_title_for_search(title)
    if short_t and short_t.lower() != title.lower():
        if author_last:
            queries.append({"title": short_t, "author": author_last})
        queries.append({"title": short_t})

    best_doc: dict[str, Any] | None = None
    best_score = -1

    for q in queries:
        params = urllib.parse.urlencode(
            {**q, "limit": 5, "fields": "key,title,author_name,cover_i,subject,first_publish_year,isbn"}
        )
        data = http_get_json(f"https://openlibrary.org/search.json?{params}", timeout=18, retries=1)
        if not data or not data.get("docs"):
            continue
        for doc in data["docs"]:
            s = score_ol_doc(doc, title, first_author)
            if s > best_score:
                best_score = s
                best_doc = doc
        if best_score >= 18:
            break

    if not best_doc or best_score < 6:
        return {"source": None, "cover_url": None, "description": None, "subjects": [], "ol_key": None}

    cover_i = best_doc.get("cover_i")
    isbns = [str(i) for i in (best_doc.get("isbn") or []) if isinstance(i, str) and len(i) in (10, 13)][:3]
    cover_url = f"https://covers.openlibrary.org/b/id/{cover_i}-M.jpg" if cover_i else None
    ol_key = best_doc.get("key")
    description = None

    if ol_key:
        work = http_get_json(f"https://openlibrary.org{ol_key}.json", timeout=15, retries=1)
        if work:
            description = extract_description(work.get("description"))

    # Keep only concise, clean subjects (drop nyt:* and similar machine tags).
    raw_subjects = best_doc.get("subject") or []
    subjects = [
        normalize_text(s)
        for s in raw_subjects
        if isinstance(s, str) and not s.lower().startswith("nyt:") and len(s) < 60
    ][:12]

    return {
        "source": "openlibrary",
        "cover_url": cover_url,
        "isbns": isbns,
        "description": description,
        "subjects": subjects,
        "ol_key": ol_key,
    }


def pick_preferred_isbn(isbns: list[str] | None) -> str | None:
    cleaned = [re.sub(r"[^0-9Xx]", "", str(i)).upper() for i in (isbns or []) if i]
    for val in cleaned:
        if len(val) == 13 and val.isdigit():
            return val
    for val in cleaned:
        if len(val) == 10:
            return val
    return None


def lookup_google_books(title: str, author: str, api_key: str) -> dict[str, Any]:
    first_author = author.split(",", 1)[0].strip() if author else ""
    author_last = first_author.split()[-1] if first_author else ""
    short_t = clean_title_for_search(title)
    q = f'intitle:"{short_t}"' + (f" inauthor:{author_last}" if author_last else "")
    params = urllib.parse.urlencode({"q": q, "maxResults": 3, "key": api_key})
    data = http_get_json(f"https://www.googleapis.com/books/v1/volumes?{params}", timeout=15, retries=1)
    if not data or not data.get("items"):
        return {"cover_url": None, "description": None, "categories": [], "isbns": []}
    vi = data["items"][0].get("volumeInfo", {})
    links = vi.get("imageLinks") or {}
    thumb = links.get("thumbnail") or links.get("smallThumbnail")
    if thumb and thumb.startswith("http://"):
        thumb = "https://" + thumb[len("http://") :]
    ids = [
        ident.get("identifier")
        for ident in (vi.get("industryIdentifiers") or [])
        if ident.get("type") in ("ISBN_13", "ISBN_10") and ident.get("identifier")
    ]
    return {
        "cover_url": thumb,
        "description": extract_description(vi.get("description")),
        "categories": vi.get("categories") or [],
        "isbns": ids,
    }


def find_existing_cover(book_id: str) -> str | None:
    for ext in ("jpg", "png", "webp"):
        p = COVERS_DIR / f"{book_id}.{ext}"
        if p.exists() and p.stat().st_size >= 1500:
            return f"assets/covers/{book_id}.{ext}"
    return None


# Known placeholder image SHA-1 hashes returned by third-party APIs (e.g., Google Books "no image available").
KNOWN_PLACEHOLDER_SHA1 = {
    "6d8c7610b23233210e942c442da6e1b740629864",
}


def download_cover(book_id: str, url: str) -> str | None:
    data = http_get_bytes(url, timeout=20, retries=1)
    if not data:
        return None
    if hashlib.sha1(data).hexdigest() in KNOWN_PLACEHOLDER_SHA1:
        return None
    ext = detect_image_ext(data)
    if not ext:
        return None
    out_path = COVERS_DIR / f"{book_id}.{ext}"
    out_path.write_bytes(data)
    return f"assets/covers/{book_id}.{ext}"


def enrich_book(
    book: dict[str, Any],
    cache: dict[str, dict[str, Any]],
    google_api_key: str,
    refresh_cache: bool,
) -> dict[str, Any]:
    bid = book["id"]
    with _cache_lock:
        cached = None if refresh_cache else cache.get(bid)

    if cached is None:
        meta = lookup_open_library(book["title"], book["author"])
        if google_api_key and (not meta.get("cover_url") or not meta.get("description")):
            gb = lookup_google_books(book["title"], book["author"], google_api_key)
            if not meta.get("cover_url") and gb.get("cover_url"):
                meta["cover_url"] = gb["cover_url"]
                meta["cover_source"] = "googlebooks"
            if not meta.get("description") and gb.get("description"):
                meta["description"] = gb["description"]
                meta["description_source"] = "googlebooks"
            if gb.get("categories"):
                meta["gb_categories"] = gb["categories"]
            if not meta.get("isbns") and gb.get("isbns"):
                meta["isbns"] = gb["isbns"]
        with _cache_lock:
            cache[bid] = meta
    else:
        meta = cached

    cover_path = find_existing_cover(bid)
    if not cover_path and meta.get("cover_url"):
        cover_path = download_cover(bid, meta["cover_url"])
    if not cover_path:
        for isbn in meta.get("isbns") or []:
            cover_path = download_cover(bid, f"https://covers.openlibrary.org/b/isbn/{isbn}-M.jpg?default=false")
            if cover_path:
                break

    enriched = dict(book)
    enriched["cover"] = cover_path
    enriched["isbn"] = pick_preferred_isbn(meta.get("isbns"))
    enriched["description"] = meta.get("description")
    enriched["subjects"] = meta.get("subjects") or []
    enriched["ol_key"] = meta.get("ol_key")
    return enriched


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def build_public_books(enriched: list[dict[str, Any]], formats_map: dict[str, dict[str, str]]) -> list[dict[str, Any]]:
    public = []
    for b in enriched:
        fmt_entry = formats_map.get(b["id"], {})
        fmt_label = fmt_entry.get("format") if isinstance(fmt_entry, dict) else fmt_entry
        topic_label = fmt_entry.get("topic") if isinstance(fmt_entry, dict) else ""
        public.append(
            {
                "id": b["id"],
                "year": b["year"],
                "category": b["category"],
                "award_category": b["award_category"],
                "format": fmt_label or "",
                "topic": topic_label or "",
                "title": b["title"],
                "author": b["author"],
                "isbn": b.get("isbn") or "",
                "cover": b["cover"],
            }
        )
    return public


def classify_new_book(enriched_book: dict[str, Any]) -> dict[str, str]:
    """Classify a single newly fetched book without modifying existing entries."""
    from classify_formats import classify_from_summary, classify_topic, classify_without_summary

    if enriched_book.get("description"):
        fmt, src = classify_from_summary(enriched_book)
    else:
        fmt, src = classify_without_summary(enriched_book)
    return {"format": fmt, "topic": classify_topic(enriched_book), "source": src}


def write_meta() -> None:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    save_json(META_PATH, {"last_updated": today})


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch JBF Book Award winners, covers, and descriptions.")
    parser.add_argument("--workers", type=int, default=6, help="Concurrent HTTP workers (default: 6)")
    parser.add_argument("--limit", type=int, default=0, help="Limit books enriched (0 = all, useful for smoke tests)")
    parser.add_argument("--year", type=int, default=None, help="Restrict JBF Algolia query to a single award year")
    parser.add_argument(
        "--only-new",
        action="store_true",
        help="Incremental mode: only fetch covers/descriptions and classify books not already in data/books.json",
    )
    parser.add_argument("--refresh-cache", action="store_true", help="Ignore cached metadata lookups")
    parser.add_argument("--merge-only", action="store_true", help="Skip network calls and rebuild data/books.json from books_raw.json + formats.json")
    args = parser.parse_args()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    COVERS_DIR.mkdir(parents=True, exist_ok=True)

    formats_map = load_json(FORMATS_PATH, {})

    if args.merge_only:
        enriched = load_json(RAW_PATH, [])
        if not enriched:
            print("ERROR: data/books_raw.json not found. Run without --merge-only first.", file=sys.stderr)
            return 1
        public = build_public_books(enriched, formats_map)
        save_json(OUTPUT_PATH, public)
        with_format = sum(1 for b in public if b["format"])
        print(f"Rebuilt {OUTPUT_PATH} ({len(public)} books, {with_format} with format labels).")
        return 0

    hits = fetch_jbf_records(year=args.year)
    books = group_books(hits)

    existing_public: list[dict[str, Any]] = load_json(OUTPUT_PATH, [])
    if args.only_new:
        existing_ids = {b["id"] for b in existing_public}
        books = [b for b in books if b["id"] not in existing_ids]
        if not books:
            print("No new books found. Existing data/books.json left unchanged.")
            return 0
        print(f"Found {len(books)} new book(s) to fetch and classify.")

    if args.limit > 0:
        books = books[: args.limit]
        print(f"Limiting enrichment to first {len(books)} books.")

    cache: dict[str, dict[str, Any]] = load_json(CACHE_PATH, {})
    google_api_key = os.environ.get("GOOGLE_BOOKS_API_KEY", "").strip()
    if google_api_key:
        print("Google Books fallback enabled via GOOGLE_BOOKS_API_KEY.")
    else:
        print("Google Books fallback disabled (set GOOGLE_BOOKS_API_KEY to enable).")

    enriched: list[dict[str, Any]] = []
    done = 0
    total = len(books)

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = {
            pool.submit(enrich_book, book, cache, google_api_key, args.refresh_cache): book["id"]
            for book in books
        }
        for fut in concurrent.futures.as_completed(futures):
            enriched.append(fut.result())
            done += 1
            if done % 50 == 0 or done == total:
                print(f"  Progress: {done}/{total}")
                if not args.only_new:
                    with _cache_lock:
                        save_json(CACHE_PATH, cache)

    enriched.sort(key=lambda b: (-b["year"], b["category"], b["title"].lower()))

    if args.only_new:
        # Classify only the newly discovered books and preserve all existing entries untouched.
        for b in enriched:
            if b["id"] not in formats_map:
                formats_map[b["id"]] = classify_new_book(b)
        save_json(FORMATS_PATH, formats_map)

        new_public = build_public_books(enriched, formats_map)
        merged = existing_public + new_public
        merged.sort(key=lambda b: (-b["year"], b["category"], b["title"].lower()))
        save_json(OUTPUT_PATH, merged)
        write_meta()

        covers_found = sum(1 for b in enriched if b["cover"])
        desc_found = sum(1 for b in enriched if b["description"])
        print("\nIncremental Update Summary:")
        print(f"  New books added:      {len(new_public)}")
        print(f"  Total books now:      {len(merged)}")
        print(f"  New covers cached:    {covers_found}/{len(new_public)}")
        print(f"  New descriptions:     {desc_found}/{len(new_public)}")
        return 0

    save_json(RAW_PATH, enriched)
    public = build_public_books(enriched, formats_map)
    save_json(OUTPUT_PATH, public)
    write_meta()

    covers_found = sum(1 for b in enriched if b["cover"])
    desc_found = sum(1 for b in enriched if b["description"])
    subj_found = sum(1 for b in enriched if b["subjects"])
    cats = Counter(b["category"] for b in enriched)

    print("\nSummary:")
    print(f"  Total books:          {len(enriched)}")
    print(f"  Distilled categories: {len(cats)}")
    print(f"  Covers cached:        {covers_found}/{len(enriched)} ({covers_found * 100 // max(1, len(enriched))}%)")
    print(f"  Descriptions found:   {desc_found}/{len(enriched)} ({desc_found * 100 // max(1, len(enriched))}%)")
    print(f"  Subjects found:       {subj_found}/{len(enriched)} ({subj_found * 100 // max(1, len(enriched))}%)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
