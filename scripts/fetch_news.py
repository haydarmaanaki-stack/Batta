import calendar
import hashlib
import json
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

import feedparser

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "news.json"
MAX_PER_FEED = 35
MAX_AGE_DAYS = 30
MAX_TOTAL = 500

# Feed sections are mapped directly to the closest Batta category.
# The DR general feed is classified by explicit topic signals below.
FEEDS = [
    ("DR", "https://www.dr.dk/nyheder/service/feeds/allenyheder", "general"),
    ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml", "International politik"),
    ("The Guardian World", "https://www.theguardian.com/world/rss", "International politik"),
    ("BBC Technology", "https://feeds.bbci.co.uk/news/technology/rss.xml", "Teknologi og AI"),
    ("The Guardian Technology", "https://www.theguardian.com/uk/technology/rss", "Teknologi og AI"),
    ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index", "Teknologi og AI"),
    ("BBC Science", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml", "Videnskab"),
    ("ScienceDaily", "https://www.sciencedaily.com/rss/all.xml", "Videnskab"),
    ("PC Gamer", "https://www.pcgamer.com/rss/", "Gaming"),
    ("Smithsonian History", "https://www.smithsonianmag.com/rss/history/", "Historie og arkæologi"),
]

# Use word-boundary expressions and strong topic signals. Avoid vague fragments
# such as "art", "book" and "tech" that match unrelated words.
DR_RULES = {
    "International politik": [
        r"\b(krig|krigen|konflikt|invasion|angreb|våbenhvile|fredsforhandling)\b",
        r"\b(ukraine|rusland|israel|gaza|iran|kina|usa|nato)\b",
        r"\b(trump|putin|zelenskyj|netanyahu|macron|statsminister|udenrigsminister)\b",
        r"\b(valg|regering|folketing|parlament|diplomati|sanktioner|præsident)\b",
    ],
    "Teknologi og AI": [
        r"\b(kunstig intelligens|ai-model|chatbot|robot|chip|halvleder|cyberangreb)\b",
        r"\b(software|teknolog|digitalisering|computer|smartphone|databrud)\b",
        r"\b(openai|google|microsoft|apple|nvidia|meta)\b",
    ],
    "Videnskab": [
        r"\b(forskere|forskning|videnskab|studie|forsøg|opdagelse|forskningsprojekt)\b",
        r"\b(nasa|astronomi|universet|planet|klima|biologi|fysik|medicin|genetik)\b",
    ],
    "Gaming": [
        r"\b(computerspil|videospil|gaming|playstation|xbox|nintendo|steam)\b",
        r"\b(spiludvikler|spiludgivelse|spilbranche|rollespil|esport)\b",
    ],
    "Kultur og filosofi": [
        r"\b(kunstudstilling|forfatter|roman|litteratur|filosofi|filosof|teater|museum)\b",
        r"\b(filmfestival|instruktør|skuespiller|kunstner|kulturarv|religion|etik)\b",
    ],
    "Historie og arkæologi": [
        r"\b(arkæolog|arkæologi|udgravning|viking|middelalder|oldtiden|fortidsminde)\b",
        r"\b(historisk|historie|romerriget|oldtid|gravfund|fundsted|ruiner)\b",
    ],
}

SPORTS_RE = re.compile(
    r"\b(fodbold|superliga|premier league|champions league|europa league|"
    r"landshold|håndbold|tennis|formel 1|grand prix|cykelløb|tour de france|"
    r"målmand|trænerdebut|transfer|kampreferat|sportsdirektør)\b",
    re.IGNORECASE,
)

def clean_html(value):
    value = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", value).strip()

def entry_summary(entry):
    summary = entry.get("summary") or entry.get("description") or ""
    if not summary and entry.get("content"):
        summary = " ".join(part.get("value", "") for part in entry.content)
    return clean_html(summary)[:1200]

def parse_date(entry):
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed:
        try:
            return datetime.fromtimestamp(calendar.timegm(parsed), timezone.utc).isoformat()
        except (OverflowError, OSError, ValueError):
            pass
    return None

def classify(title, summary, feed_category):
    if feed_category != "general":
        return feed_category
    text = unicodedata.normalize("NFKC", (title + " " + summary).lower())
    scores = {
        category: sum(1 for pattern in patterns if re.search(pattern, text))
        for category, patterns in DR_RULES.items()
    }
    best = max(scores, key=scores.get)
    # General Danish news defaults to Denmark and society; do not force a
    # weak keyword match into a specialist category.
    return best if scores[best] >= 1 else "Danmark og samfund"

def title_key(title):
    return re.sub(r"[^a-z0-9æøå]+", "", title.lower())

def main():
    existing = {}
    if OUTPUT.exists():
        try:
            existing = {
                item["id"]: item
                for item in json.loads(OUTPUT.read_text(encoding="utf-8")).get("articles", [])
            }
        except (OSError, ValueError, KeyError, TypeError):
            existing = {}

    collected = {}
    feeds_with_entries = 0
    feed_report = []

    for source, url, feed_category in FEEDS:
        print(f"Reading {source}: {url}")
        feed = feedparser.parse(url)
        entries = getattr(feed, "entries", [])
        if getattr(feed, "bozo", False):
            print(f"Feed warning for {source}: {getattr(feed, 'bozo_exception', 'unknown error')}")
        if not entries:
            feed_report.append({"source": source, "count": 0, "status": "empty_or_unavailable"})
            print(f"No entries received from {source}.")
            continue

        feeds_with_entries += 1
        accepted = 0
        for entry in entries[:MAX_PER_FEED]:
            link = (entry.get("link") or "").strip()
            title = clean_html(entry.get("title", ""))
            if not link or not title:
                continue

            # Batta has no sports section; keep sports headlines out rather
            # than mislabelling them as politics, culture or society.
            if SPORTS_RE.search(title):
                continue

            summary = entry_summary(entry)
            published = parse_date(entry)
            category = classify(title, summary, feed_category)
            article_id = hashlib.sha256(link.encode("utf-8")).hexdigest()[:20]
            collected[article_id] = {
                "id": article_id,
                "title": title,
                "summary": summary,
                "url": link,
                "source": source,
                "category": category,
                "published": published,
            }
            accepted += 1

        feed_report.append({"source": source, "count": accepted, "status": "ok"})
        print(f"Accepted {accepted} stories from {source}.")

    if not collected and not existing:
        raise RuntimeError("No RSS stories fetched. Existing news file was left untouched.")

    # Keep only recent stories and collapse identical headlines syndicated by
    # multiple sources. Prefer the version with the fuller description.
    cutoff = datetime.now(timezone.utc) - timedelta(days=MAX_AGE_DAYS)
    merged = {**existing, **collected}
    recent = []
    for item in merged.values():
        raw_date = item.get("published")
        try:
            parsed_date = datetime.fromisoformat(raw_date.replace("Z", "+00:00")) if raw_date else None
        except (TypeError, ValueError):
            parsed_date = None
        if parsed_date and parsed_date < cutoff:
            continue
        recent.append(item)

    unique = {}
    for item in recent:
        key = title_key(item.get("title", ""))
        if not key:
            continue
        previous = unique.get(key)
        if previous is None or len(item.get("summary", "")) > len(previous.get("summary", "")):
            unique[key] = item

    articles = sorted(
        unique.values(),
        key=lambda item: item.get("published") or "",
        reverse=True,
    )[:MAX_TOTAL]

    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "feeds_ok": feeds_with_entries,
        "feeds_total": len(FEEDS),
        "feed_report": feed_report,
        "articles": articles,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"Saved {len(articles)} recent unique stories. "
        f"{len(collected)} fetched before filtering; "
        f"{feeds_with_entries}/{len(FEEDS)} feeds returned entries."
    )

if __name__ == "__main__":
    main()
