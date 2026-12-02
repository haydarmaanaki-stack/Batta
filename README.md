# Batta

Batta is a personal Danish-language news dashboard, published as a static website with GitHub Pages.

## What it does

- Displays RSS stories in seven interest categories.
- Supports searching, sorting, and locally saved stories.
- Links readers to the original publisher.
- Collects RSS feeds automatically with GitHub Actions.

## Categories

International politik; Teknologi og AI; Videnskab; Gaming; Danmark og samfund; Kultur og filosofi; Historie og arkæologi.

## How updates work

The scheduled GitHub Actions workflow runs hourly and updates data/news.json. It can also be run manually from the Actions tab. New feed entries are deduplicated by their article URL. The dashboard reads this JSON file directly.

Current RSS sources are configured in scripts/fetch_news.py. Some publishers may change or disable feeds; the collection log reports feeds that return no entries.

## Important limitations

- Batta does not use AI in this version. Summaries are descriptions supplied by the RSS publisher, not AI-generated analysis.
- Category assignment is based on the feed's topic and simple keyword rules; it can occasionally be imperfect.
- Availability and update frequency depend on publisher RSS feeds and GitHub Actions.
- Article text remains on the publisher's website. Batta displays headlines, short feed descriptions, source names, and links.
- The public repository contains the site's code and collected RSS metadata.

## Development

The site is plain HTML, CSS, and JavaScript. The collector uses Python and feedparser.
