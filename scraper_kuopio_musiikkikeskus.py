#!/usr/bin/env python3
"""
Kuopion Musiikkikeskus (https://www.kuopionmusiikkikeskus.fi/ohjelmisto/): the
concert hall's programme. Each programme item has its own page with the
schema.org event data (date and time, ticket link); the index lists them.

Usage:
  python scraper_kuopio_musiikkikeskus.py
"""

import re
import sys
from datetime import date

from citysites import get, gig, jsonld_events, iso_start, save_city, ticket_of

INDEX = "https://www.kuopionmusiikkikeskus.fi/ohjelmisto/"
ITEM = re.compile(r'href="(https://www\.kuopionmusiikkikeskus\.fi/ohjelmisto/([a-z0-9][a-z0-9-]*)/)"')
VENUE = "Kuopion Musiikkikeskus"
CITY = "Kuopio"
KEY = "kuopio"


def item_pages() -> list[str]:
    html = get(INDEX)
    if html is None:
        return []
    pages, seen = [], set()
    for url, _slug in ITEM.findall(html):
        if url not in seen:
            seen.add(url)
            pages.append(url)
    return pages


def main() -> int:
    today = date.today().isoformat()
    scraped = []
    for page in item_pages():
        html = get(page)
        if html is None:
            continue
        for ev in jsonld_events(html):
            start = iso_start(ev.get("startDate"))
            title = ev.get("name")
            if not start or not title or start[:10] < today:
                continue
            scraped.append(gig(CITY, VENUE, title, start, page, ticket_of(ev, page)))
    save_city(KEY, scraped, "Kuopion Musiikkikeskus")
    return 0 if scraped else 1


if __name__ == "__main__":
    sys.exit(main())
