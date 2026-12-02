import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from email.utils import parsedate_to_datetime

import feedparser

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "news.json"
MAX_PER_FEED = 35

# RSS feeds are public editorial feeds. The site links readers to the original articles.
FEEDS = [
    ("DR", "https://www.dr.dk/nyheder/service/feeds/allenyheder", "general"),
    ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml", "International politik"),
    ("BBC Technology", "https://feeds.bbci.co.uk/news/technology/rss.xml", "Teknologi og AI"),
    ("BBC Science", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml", "Videnskab"),
    ("BBC Culture", "https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml", "Kultur og filosofi"),
    ("PC Gamer", "https://www.pcgamer.com/rss/", "Gaming"),
    ("Smithsonian History", "https://www.smithsonianmag.com/rss/history/", "Historie og arkæologi"),
]

RULES = {
    "International politik": ["world", "war", "conflict", "election", "president", "government", "nato", "ukraine", "russia", "china", "israel", "gaza", "iran", "diplomacy", "politics", "foreign", "military", "krig", "valg", "regering", "rusland", "kina", "trump", "putin"],
    "Teknologi og AI": ["technology", "tech", "artificial intelligence", " ai ", "software", "robot", "chip", "cyber", "computer", "digital", "teknologi", "kunstig intelligens", "openai", "google", "microsoft"],
    "Videnskab": ["science", "research", "scientist", "study", "space", "climate", "physics", "biology", "discovery", "forskning", "videnskab", "astronomi", "nasa"],
    "Gaming": ["gaming", "video game", "videogame", "playstation", "xbox", "nintendo", "steam", "pc game", "game studio", "spiludgivelse", "gameplay", "rpg", "dlc"],
    "Danmark og samfund": ["denmark", "danish", "folketing", "danmark", "dansk", "kommun", "skole", "education", "society", "economy", "welfare", "samfund", "uddannelse", "økonomi", "minister", "folkeskole"],
    "Kultur og filosofi": ["culture", "philosophy", "art", "literature", "book", "museum", "religion", "ethics", "kultur", "filosofi", "kunst", "litteratur", "film", "music"],
    "Historie og arkæologi": ["history", "historical", "archaeology", "archaeological", "ancient", "excavation", "artifact", "viking", "historie", "arkæologi", "oldtiden", "udgravning", "roman", "egypt", "medieval"],
}

def clean_html(value):
    value = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\\s+", " ", value).strip()

def parse_date(entry):
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed:
        try:
            from time import mktime
            return datetime.fromtimestamp(mktime(parsed), timezone.utc).isoformat()
        except (OverflowError, OSError, ValueError):
            pass
    for key in ("published", "updated", "created"):
        raw = entry.get(key)
        if raw:
            try:
                dt = parsedate_to_datetime(raw)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt.astimezone(timezone.utc).isoformat()
            except (TypeError, ValueError, OverflowError):
                pass
    return None

def classify(title, summary, feed_category):
    if feed_category != "general":
        return feed_category
    text = (" " + (title + " " + summary).lower() + " ")
    scores = {category: sum(1 for word in words if word in text) for category, words in RULES.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] else "Danmark og samfund"

def main():
    existing = {}
    if OUTPUT.exists():
        try:
            existing = {a["id"]: a for a in json.loads(OUTPUT.read_text(encoding="utf-8")).get("articles", [])}
        except (OSError, ValueError, KeyError, TypeError):
            existing = {}

    collected = {}
    successful_feeds = 0
    for source, url, feed_category in FEEDS:
        print(f"Reading {source}: {url}")
        feed = feedparser.parse(url)
        if getattr(feed, "bozo", False):
            print(f"Feed warning for {source}: {getattr(feed, 'bozo_exception', 'unknown error')}")
        if not feed.entries:
            print(f"No entries received from {source}; continuing.")
            continue
        successful_feeds += 1
        for entry in feed.entries[:MAX_PER_FEED]:
            link = entry.get("link", "").strip()
            title = clean_html(entry.get("title", ""))
            if not link or not title:
                continue
            summary = clean_html(entry.get("summary", entry.get("description", "")))[:900]
            article_id = hashlib.sha256(link.encode("utf-8")).hexdigest()[:20]
            collected[article_id] = {
                "id": article_id,
                "title": title,
                "summary": summary,
                "url": link,
                "source": source,
                "category": classify(title, summary, feed_category),
                "published": parse_date(entry),
            }

    # Do not replace a populated archive with an empty result if feeds are temporarily unavailable.
    if not collected and not existing:
        raise RuntimeError("No RSS articles were fetched. Keeping the current data file unchanged.")
    merged = {**existing, **collected}
    articles = sorted(
        merged.values(),
        key=lambda item: item.get("published") or "",
        reverse=True,
    )[:500]
    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "feeds_ok": successful_feeds,
        "articles": articles,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {len(articles)} articles ({len(collected)} fetched in this run; {successful_feeds}/{len(FEEDS)} feeds returned entries).")

if __name__ == "__main__":
    main()

# Collector configuration verified by the first scheduled test run.
