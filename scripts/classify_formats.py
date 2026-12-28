#!/usr/bin/env python3
"""Classify James Beard winning books into a controlled Format vocabulary.

Reads gitignored `data/books_raw.json` (which contains Open Library descriptions
and subject tags) and writes `data/formats.json` keyed by book ID with:
  - format: one of the 7 controlled format labels
  - source: "summary" | "subjects+category" | "category_fallback"

Existing entries with `manual: true` are preserved across reruns.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
RAW_PATH = ROOT / "data" / "books_raw.json"
FORMATS_PATH = ROOT / "data" / "formats.json"

ALLOWED_FORMATS = (
    "Cookbook",
    "Beverage Guide",
    "History & Reference",
    "Essays & Memoir",
    "Visual & Photo",
    "Advocacy & Issues",
    "Technique Manual",
)

CATEGORY_DEFAULT_FORMAT: dict[str, str] = {
    "Food Issues": "Advocacy & Issues",
    "Photography": "Visual & Photo",
    "Beverages": "Beverage Guide",
    "Reference": "History & Reference",
    "Writing": "Essays & Memoir",
    "Techniques": "Technique Manual",
    "Professional": "Technique Manual",
    "Baking": "Cookbook",
    "General": "Cookbook",
    "International": "Cookbook",
    "American": "Cookbook",
    "Single Subject": "Cookbook",
    "Health": "Cookbook",
    "Vegetables": "Cookbook",
    "Entertaining": "Cookbook",
    "Best Book": "Cookbook",
    "Hall of Fame": "Cookbook",
    "Emerging Voice": "Cookbook",
}


def has_any(text: str, patterns: tuple[str, ...]) -> bool:
    return any(re.search(p, text, re.I) for p in patterns)


def count_hits(text: str, patterns: tuple[str, ...]) -> int:
    return sum(1 for p in patterns if re.search(p, text, re.I))


def classify_from_summary(book: dict[str, Any]) -> tuple[str, str]:
    desc = (book.get("description") or "").strip()
    subjects = " ".join(book.get("subjects") or [])
    title = book.get("title") or ""
    cat = book.get("category") or ""
    award_cat = book.get("award_category") or ""

    # Award-category hard anchors where the award itself defines the format cleanly.
    if cat == "Photography":
        return "Visual & Photo", "summary"
    if cat == "Food Issues":
        return "Advocacy & Issues", "summary"
    if award_cat in ("Beverage without Recipes", "Wine & Spirits"):
        return "Beverage Guide", "summary"

    # Weighted signals grounded in the real summary (plus title for clear genre markers).
    # Avoid scanning raw Open Library subjects for beverage words, since general food books
    # frequently mention "wine" or "coffee" in passing.
    scores = {fmt: 0 for fmt in ALLOWED_FORMATS}

    # Strong reference anchors (prevent encyclopedias/histories from flipping to Cookbook).
    if has_any(
        title,
        (
            r"\bencyclopedia\b",
            r"\bdictionary\b",
            r"\boxford companion\b",
            r"\blarousse\b",
            r"\bcompendium\b",
            r"\bculinary history\b",
            r"\bon food and cooking\b",
            r"\ba geography of\b",
        ),
    ):
        scores["History & Reference"] += 10

    # Cookbook / recipe collection signals
    scores["Cookbook"] += 2 * count_hits(
        desc,
        (
            r"\brecipes?\b",
            r"\bdishes?\b",
            r"\bmeals?\b",
            r"\bcookbook\b",
            r"\bmenus?\b",
            r"\bstep[- ]by[- ]step\b",
            r"\bpantry\b",
        ),
    )
    if re.search(r"\b(\d{2,4}\+?)\s+(?:[a-z]+\s+){0,2}recipes?\b", desc, re.I):
        scores["Cookbook"] += 4
    if re.search(r"\bcookbook\b", title, re.I):
        scores["Cookbook"] += 4

    # Beverage Guide signals (require beverage focus in title or strong density in description)
    bev_title_hits = count_hits(
        title,
        (
            r"\bwine\b",
            r"\bcocktails?\b",
            r"\bspirits?\b",
            r"\bwhiskey|whisky|bourbon|rum|gin|vodka|tequila|mezcal|soju|sake\b",
            r"\bbeer\b|\bale\b|\bbrewing\b",
            r"\btea\b|\bcoffee\b|\bespresso\b",
            r"\bdrinks?\b|\bbartender|mixology\b|\bsommelier\b",
        ),
    )
    bev_desc_hits = count_hits(
        desc,
        (
            r"\bwinemaker|winery|vineyard|viticulture\b",
            r"\bcocktails?\b",
            r"\bspirits?\b",
            r"\bwhiskey|whisky|bourbon|rum|gin|vodka|tequila|mezcal|soju|sake\b",
            r"\bbrewing\b|\bbreweries\b",
            r"\bbartender|mixology\b",
            r"\bsommelier\b",
        ),
    )
    scores["Beverage Guide"] += 4 * bev_title_hits + 2 * bev_desc_hits

    # History & Reference signals
    scores["History & Reference"] += 2 * count_hits(
        desc,
        (
            r"\bencyclopedia\b",
            r"\bdictionary\b",
            r"\bcompendium\b",
            r"\breference\b",
            r"\bhistory of\b",
            r"\bhistorical\b",
            r"\bscience of\b",
            r"\banthropolog",
            r"\bscholar",
            r"\barchive\b",
            r"\bdefinitive\b",
            r"\borigins? of\b",
        ),
    )

    # Essays & Memoir signals
    scores["Essays & Memoir"] += 2 * count_hits(
        desc,
        (
            r"\bmemoir\b",
            r"\bessays?\b",
            r"\bautobiograph",
            r"\bbiograph",
            r"\btravelogue\b",
            r"\bnarrative\b",
            r"\bcoming[- ]of[- ]age\b",
            r"\bliterary\b",
            r"\bprose\b",
        ),
    )

    # Advocacy & Issues signals
    scores["Advocacy & Issues"] += 2 * count_hits(
        f"{title}\n{desc}",
        (
            r"\bprison|incarcerat",
            r"\bclimate\b",
            r"\bsustainab",
            r"\bfood justice\b",
            r"\bpolicy\b|\bpolitics\b|\bpolitical\b",
            r"\bactivis",
            r"\bhunger\b|\bpoverty\b|\bequity\b",
            r"\bfactory farm",
            r"\bfood industry\b",
            r"\bfuture of\b.*\bfood\b",
            r"\bcooking\b.*\bcrisis\b",
        ),
    )

    # Technique Manual signals
    scores["Technique Manual"] += 2 * count_hits(
        desc,
        (
            r"\bmastering\b|\btechniques?\b",
            r"\bfundamentals?\b",
            r"\bprofessional kitchen",
            r"\bculinary school\b",
            r"\bchef's guide\b",
            r"\bknife skills?\b",
            r"\bferment",
            r"\bbutcher",
            r"\bpastry chef\b",
            r"\bformulations?\b",
            r"\bscience & lore\b",
        ),
    )

    # Prior from the distilled award category to break ties cleanly.
    default_fmt = CATEGORY_DEFAULT_FORMAT.get(cat, "Cookbook")
    scores[default_fmt] += 4

    best_fmt = max(ALLOWED_FORMATS, key=lambda f: scores[f])
    return best_fmt, "summary"


def classify_without_summary(book: dict[str, Any]) -> tuple[str, str]:
    subjects = " ".join(book.get("subjects") or [])
    title = book.get("title") or ""
    cat = book.get("category") or ""
    award_cat = book.get("award_category") or ""
    source = "subjects+category" if subjects else "category_fallback"

    if cat == "Photography":
        return "Visual & Photo", source
    if cat == "Food Issues":
        return "Advocacy & Issues", source
    if cat == "Beverages":
        return "Beverage Guide", source
    if cat == "Reference":
        if has_any(title, (r"\bencyclopedia\b|\bdictionary\b|\bhistory\b|\bscience\b|\bcompendium\b",)):
            return "History & Reference", source
        return "History & Reference", source
    if cat == "Writing":
        if has_any(subjects + " " + title, (r"\bprison|justice|politics|industry|policy|food system|agriculture|crisis\b",)):
            return "Advocacy & Issues", source
        return "Essays & Memoir", source
    if cat == "Techniques":
        return "Technique Manual", source
    if cat == "Professional":
        if has_any(title, (r"\brecipes?\b|\bcookbook\b",)) and not has_any(
            title, (r"\btechnique\b|\bmanual\b|\bfundamentals?\b|\bskills?\b|\bart of\b|\bscience of\b",)
        ):
            return "Cookbook", source
        return "Technique Manual", source

    # For Best Book, Hall of Fame, Emerging Voice, and broad cooking categories,
    # inspect award_cat / subjects / title cleanly.
    if award_cat in ("Cookbook of the Year", "Cookbook Hall of Fame"):
        if has_any(title, (r"\bmemoir\b|\bessays?\b|\blife\b|\bjourney\b",)) and not has_any(title, (r"\brecipes?\b|\bcookbook\b|\bcooking\b",)):
            return "Essays & Memoir", source
        if has_any(title, (r"\bencyclopedia\b|\bcompanion\b|\bon food and cooking\b|\bhistory of\b",)):
            return "History & Reference", source
        return "Cookbook", source

    if has_any(title, (r"\bwine\b|\bcocktails?\b|\bspirits?\b|\bbeer\b|\bwhisky\b|\bwhiskey\b|\bdrinks?\b|\btea\b|\bcoffee\b",)):
        if has_any(title, (r"\bguide\b|\batlas\b|\bcompanion\b|\bencyclopedia\b|\bdrinks?\b|\bcocktails?\b|\bwine\b|\bbeer\b|\bspirits?\b",)):
            return "Beverage Guide", source

    if has_any(subjects, (r"\bencyclopedia\b|\bhistory\b|\bdictionary\b",)) and not has_any(title, (r"\brecipes?\b|\bcookbook\b",)):
        return "History & Reference", source

    if has_any(title, (r"\bhistory of\b|\bencyclopedia\b|\bcompanion\b",)) and not has_any(title, (r"\brecipes?\b|\bcookbook\b",)):
        return "History & Reference", source

    if has_any(title, (r"\bmemoir\b|\bessays?\b|\banthology\b",)) and not has_any(title, (r"\brecipes?\b|\bcookbook\b",)):
        return "Essays & Memoir", source

    return CATEGORY_DEFAULT_FORMAT.get(cat, "Cookbook"), source


# Ordered specific-to-general rules matched against title + real book description + subjects.
TOPIC_RULES: list[tuple[str, tuple[str, ...]]] = [
    # Specific beverages
    ("Cocktails", (r"\bcocktails?\b", r"\bmixology\b", r"\bbartender\b", r"\btiki\b", r"\bsoju\b")),
    ("Wine", (r"\bwine\b", r"\bwinemaker\b", r"\bvineyards?\b", r"\bviticulture\b", r"\bburgundy\b", r"\bbordeaux\b", r"\bcote d'or\b")),
    ("Beer & Brewing", (r"\bbeer\b", r"\bbrewing\b", r"\bbreweries\b", r"\bales?\b", r"\blager\b")),
    ("Spirits", (r"\bwhiskey\b", r"\bwhisky\b", r"\bbourbon\b", r"\btequila\b", r"\bmezcal\b", r"\bvodka\b", r"\bsake\b", r"\brum\b", r"\bspirits?\b")),
    ("Coffee & Tea", (r"\bcoffee\b", r"\bespresso\b", r"\btea\b")),
    # Specific baked goods & sweets
    ("Sourdough", (r"\bsourdough\b",)),
    ("Bread", (r"\bbread\b", r"\bloaves?\b", r"\bbaguettes?\b")),
    ("Chocolate", (r"\bchocolate\b", r"\bcacao\b")),
    ("Ice Cream", (r"\bice cream\b", r"\bgelato\b", r"\bfrozen dessert\b")),
    ("Pastry & Desserts", (r"\bpastry\b", r"\bpastries\b", r"\bdesserts?\b", r"\bcakes?\b", r"\bpies?\b", r"\bcookies?\b", r"\bconfections?\b")),
    ("Baking", (r"\bbaking\b", r"\bbaker\b", r"\bbakery\b", r"\bflour\b")),
    # Distinct techniques & ingredients
    ("Fermentation", (r"\bferment", r"\bkombucha\b", r"\bpickl", r"\bmiso\b", r"\bkimchi\b")),
    ("BBQ & Smoke", (r"\bbbq\b", r"\bbarbecue\b", r"\bsmokehouse\b", r"\bsmoke & spice\b", r"\bgrilling\b", r"\bpitmaster\b")),
    ("Seafood", (r"\bfish\b", r"\bseafood\b", r"\boysters?\b", r"\bshellfish\b", r"\bbutchery\b.*fish", r"\blobster\b")),
    ("Meat & Butchery", (r"\bbutcher", r"\bcharcuterie\b", r"\bmeat\b", r"\bpork\b", r"\bbeef\b", r"\bsteak\b", r"\bsausage\b", r"\bpig\b")),
    ("Pasta & Noodles", (r"\bpasta\b", r"\bnoodles?\b", r"\bramen\b", r"\bdumplings?\b")),
    ("Pizza", (r"\bpizza\b",)),
    ("Cheese & Dairy", (r"\bcheese\b", r"\bdairy\b", r"\bcheesemak")),
    ("Sauces", (r"\bsauces?\b", r"\bchili crisp\b", r"\bcondiments?\b", r"\bvinegar\b")),
    ("Spices & Flavor", (r"\bspices?\b", r"\bherbs?\b", r"\bsalt\b", r"\bpepper\b", r"\bsalted\b")),
    ("Soups & Stews", (r"\bsoups?\b", r"\bstews?\b", r"\bbroths?\b")),
    ("Eggs", (r"\beggs?\b",)),
    ("Rice & Grains", (r"\brice\b", r"\bgrains?\b", r"\bbeans?\b", r"\blegumes?\b")),
    ("Preserving", (r"\bcanning\b", r"\bpreserv", r"\bjams?\b", r"\bmarmalade\b")),
    # Cuisines & regions (specific first)
    ("Korean", (r"\bkorean\b", r"\bkorea\b")),
    ("Japanese", (r"\bjapanese\b", r"\bjapan\b", r"\bsushi\b", r"\bnobu\b", r"\bkyoto\b")),
    ("Chinese", (r"\bchinese\b", r"\bchina\b", r"\bsichuan\b", r"\bcantonese\b", r"\bchinatown\b", r"\bdim sum\b")),
    ("Thai", (r"\bthai\b", r"\bthailand\b")),
    ("Vietnamese", (r"\bvietnam",)),
    ("Indian", (r"\bindian\b", r"\bindia\b", r"\bmumbai\b")),
    ("Filipino", (r"\bfilipino\b", r"\bphilippines\b")),
    ("Southeast Asian", (r"\bsoutheast asia", r"\bmalaysian\b", r"\bindonesian\b")),
    ("Mexican", (r"\bmexican\b", r"\bmexico\b", r"\boaxaca", r"\byucat", r"\btacos?\b")),
    ("Puerto Rican", (r"\bpuerto ric",)),
    ("Caribbean", (r"\bcaribbean\b", r"\bcuban\b", r"\bjamaica\b")),
    ("Latin American", (r"\blatin america", r"\bperuvian\b", r"\bperu\b", r"\bbrazilian\b", r"\bargentin")),
    ("Middle Eastern", (r"\bmiddle east", r"\blebanese\b", r"\bpersian\b", r"\biranian\b", r"\bturkish\b", r"\begyptian\b", r"\bsyrian\b", r"\blevant")),
    ("Israeli", (r"\bisraeli\b", r"\bjewish\b", r"\bzahav\b")),
    ("African", (r"\bafrican\b", r"\bafrica\b", r"\bmoroccan\b", r"\bethiopian\b", r"\bwest africa", r"\bnigerian\b")),
    ("Italian", (r"\bitalian\b", r"\bitaly\b", r"\btuscany\b", r"\bsicil", r"\brome\b", r"\bvenice\b")),
    ("French", (r"\bfrench\b", r"\bfrance\b", r"\bparis\b", r"\bprovence\b", r"\bburgundy\b", r"\bquebec\b")),
    ("Spanish", (r"\bspanish\b", r"\bspain\b", r"\bbasque\b", r"\bcatalan\b", r"\btapas\b")),
    ("Nordic", (r"\bnordic\b", r"\bscandinav", r"\bdanish\b", r"\bnoma\b", r"\bswedish\b")),
    ("Irish", (r"\bireland\b", r"\birish\b")),
    ("Mediterranean", (r"\bmediterranean\b", r"\bgreek\b", r"\bgreece\b")),
    ("Eastern European", (r"\bpolish\b", r"\bukrain", r"\brussian\b", r"\bhungarian\b", r"\bgeorgian\b", r"\barmenian\b")),
    ("Appalachian", (r"\bappalach",)),
    ("Southern", (r"\bsouthern\b", r"\bcreole\b", r"\bcajun\b", r"\blowcountry\b", r"\bsoul food\b", r"\bnew orleans\b")),
    ("California", (r"\bcalifornia\b", r"\bsan francisco\b", r"\bnapa\b")),
    ("Texas", (r"\btexas\b", r"\btex[- ]mex\b")),
    ("New England", (r"\bnew england\b", r"\bmaine\b", r"\bvermont\b")),
    ("Asian", (r"\basian\b", r"\basia\b", r"\bfar east\b")),
    # Broader topics
    ("Food Policy", (r"\bprison\b", r"\bfood politics\b", r"\bsoda politics\b", r"\bfood justice\b", r"\bactivis", r"\bhunger\b", r"\bclimate\b")),
    ("Food Science", (r"\bscience of\b", r"\bscience & lore\b", r"\bphysics\b", r"\bchemistry\b", r"\bcookwise\b")),
    ("Food History", (r"\bculinary history\b", r"\bhistory of\b", r"\bgreat depression\b", r"\bmiddle class\b")),
    ("Vegetables", (r"\bvegetarian\b", r"\bvegan\b", r"\bvegetable", r"\bplant[- ]based\b", r"\bproduce\b")),
]

CATEGORY_DEFAULT_TOPIC: dict[str, str] = {
    "Food Issues": "Food Policy",
    "Photography": "Visual & Photo",
    "Beverages": "Drinks & Wine",
    "Reference": "Food History",
    "Writing": "Food Writing",
    "Techniques": "Cooking Craft",
    "Professional": "Restaurant Craft",
    "Baking": "Baking",
    "Health": "Healthy Cooking",
    "Vegetables": "Vegetables",
    "Entertaining": "Entertaining",
    "American": "American",
    "International": "World Food",
    "General": "Home Cooking",
    "Single Subject": "Specialty",
    "Best Book": "General",
    "Hall of Fame": "Classic",
    "Emerging Voice": "Home Cooking",
}


def classify_topic(book: dict[str, Any]) -> str:
    """Derive a concise 1-2 word cuisine or topic label from title + real summary."""
    title = book.get("title") or ""
    desc = book.get("description") or ""
    cat = book.get("category") or ""

    # First pass: check title alone (strongest signal of primary book topic).
    for label, patterns in TOPIC_RULES:
        if has_any(title, patterns):
            return label

    # Second pass: check first 600 chars of the real summary (avoid passing mentions late in blurb).
    lead_desc = desc[:600]
    for label, patterns in TOPIC_RULES:
        if has_any(lead_desc, patterns):
            return label

    return CATEGORY_DEFAULT_TOPIC.get(cat, "General")


def main() -> int:
    books = json.loads(RAW_PATH.read_text(encoding="utf-8"))
    existing = json.loads(FORMATS_PATH.read_text(encoding="utf-8")) if FORMATS_PATH.exists() else {}

    out: dict[str, dict[str, Any]] = {}
    fmt_counts: Counter[str] = Counter()
    src_counts: Counter[str] = Counter()
    topic_counts: Counter[str] = Counter()
    overrides: list[tuple[str, str, str, str]] = []

    for b in books:
        bid = b["id"]
        topic = classify_topic(b)
        prev = existing.get(bid)
        if isinstance(prev, dict) and prev.get("manual"):
            entry = dict(prev)
            if not entry.get("topic"):
                entry["topic"] = topic
            out[bid] = entry
            fmt_counts[entry["format"]] += 1
            src_counts["manual"] += 1
            topic_counts[entry["topic"]] += 1
            continue

        if b.get("description"):
            fmt, src = classify_from_summary(b)
        else:
            fmt, src = classify_without_summary(b)

        default_fmt = CATEGORY_DEFAULT_FORMAT.get(b["category"], "Cookbook")
        if src == "summary" and fmt != default_fmt:
            overrides.append((b["year"], b["category"], fmt, b["title"]))

        out[bid] = {"format": fmt, "topic": topic, "source": src}
        fmt_counts[fmt] += 1
        src_counts[src] += 1
        topic_counts[topic] += 1

    FORMATS_PATH.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"Classified {len(out)} books -> {FORMATS_PATH}")
    print("\nBy Format:")
    for k, v in fmt_counts.most_common():
        print(f"  {k:22s} {v:3d}")
    print(f"\nBy Topic ({len(topic_counts)} distinct, top 20):")
    for k, v in topic_counts.most_common(20):
        print(f"  {k:22s} {v:3d}")
    print("\nBy Source:")
    for k, v in src_counts.most_common():
        print(f"  {k:22s} {v:3d}")
    print(f"\nSummary overrides vs. category default ({len(overrides)}):")
    for yr, cat, fmt, title in overrides[:30]:
        print(f"  {yr}  [{cat} -> {fmt}]  {title}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
