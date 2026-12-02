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

FEEDS = [
    ("DR", "https://www.dr.dk/nyheder/service/feeds/allenyheder", "general"),
    ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml", "world"),
    ("BBC Technology", "https://feeds.bbci.co.uk/news/technology/rss.xml", "technology"),
    ("BBC Science", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml", "science"),
]

RULES = {
    "International politik": ["world", "war", "conflict", "election", "president", "government", "nato", "ukraine", "russia", "china", "israel", "gaza", "iran", "diplomacy", "politics", "foreign", "military", "krig", "valg", "regering", "nato", "ukraine", "rusland", "kina"],
    "Teknologi og AI": ["technology", "tech", "artificial intelligence", " ai ", "software", "robot", "chip", "cyber", "computer", "digital", "teknologi", "kunstig intelligens"],
    "Videnskab": ["science", "research", "scientist", "study", "space", "climate", "physics", "biology", "discovery", "forskning", "videnskab", "astronomi"],
    "Gaming": ["gaming", "video game", "videogame", "playstation", "xbox", "nintendo", "steam", "pc game", "game studio", "spiludgivelse"],
    "Danmark og samfund": ["denmark", "danish", "folketing", "danmark", "dansk", "kommun", "skole", "education", "society", "economy", "welfare", "samfund", "uddannelse", "økonomi"],
    "Kultur og filosofi": ["culture", "philosophy", "art", "literature", "book", "museum", "religion", "ethics", "kultur", "filosofi", "kunst", "litteratur"],
    "Historie og arkæologi": ["history", "historical", "archaeology", "archaeological", "ancient", "excavation", "artifact", "viking", "historie", "arkæologi", "oldtiden", "udgravning"],
}

def clean_html(value):
    value = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", value).strip()

def parse_date(entry):
    for key in ("published", "updated", "created"):
        raw = entry.get(key)
        if raw:
            try:
                dt = parsedate_to_datetime(raw)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt.astimezone(timezone.utc).isoformat()
            except Exception:
                pass
    return datetime.now(timezone.utc).isoformat()

def classify(title, summary, feed_type):
    text = (" " + (title + " " + summary).lower() + " ")
    if feed_type == "world":
        return "International politik"
    if feed_type == "technology":
        return "Teknologi og AI"
    if feed_type == "science":
        return "Videnskab"
    scores = {category: sum(1 for word in words if word in text) for category, words in RULES.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] else "Danmark og samfund"

def main():
    existing = {}
    if OUTPUT.exists():
        try:
            existing = {a["id"]: a for a in json.loads(OUTPUT.read_text(encoding="utf-8")).get("articles", [])}
        except Exception:
            existing = {}

    collected = {}
    for source, url, feed_type in FEEDS:
        print(f"Reading {source}: {url}")
        feed = feedparser.parse(url)
        if getattr(feed, "bozo", False):
            print(f"Feed warning for {source}: {getattr(feed, 'bozo_exception', 'unknown error')}")
        for entry in feed.entries[:MAX_PER_FEED]:
            link = entry.get("link", "").strip()
            title = clean_html(entry.get("title", ""))
            if not link or not title:
                continue
            summary = clean_html(entry.get("summary", entry.get("description", "")))
            summary = summary[:650]
            article_id = hashlib.sha256(link.encode("utf-8")).hexdigest()[:20]
            collected[article_id] = {
                "id": article_id,
                "title": title,
                "summary": summary,
                "url": link,
                "source": source,
                "category": classify(title, summary, feed_type),
                "published": parse_date(entry),
            }

    # Keep recently collected items and existing articles for a rolling archive.
    merged = {**existing, **collected}
    articles = sorted(merged.values(), key=lambda item: item.get("published", ""), reverse=True)[:500]
    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "articles": articles,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {len(articles)} articles ({len(collected)} fetched in this run).")

if __name__ == "__main__":
    main()
