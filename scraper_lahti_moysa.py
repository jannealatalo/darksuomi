#!/usr/bin/env python3
"""
Möysän Musaklubi, Lahti (https://moysa.fi/tapahtumat/): the club's event list,
read page by page, then each event page for its schema.org data (date, title,
ticket link). Kesä Mössö, the festival, is in festivals.py and the /festivals
page; this scraper covers the club's own gigs.

Usage:
  python scraper_lahti_moysa.py
"""

import re
import sys
from datetime import date

from citysites import get, gig, jsonld_events, iso_start, save_city, ticket_of

LIST = "https://moysa.fi/tapahtumat/"
DETAIL = re.compile(r'href="(https://moysa\.fi/tapahtumat/([a-z0-9][a-z0-9-]*)/)"')
SKIP_SLUGS = {"page", "feed"}
VENUE = "Möysän Musaklubi"
CITY = "Lahti"
KEY = "lahti"
MAX_PAGES = 8


def event_pages() -> list[str]:
    pages, seen = [], set()
    for n in range(1, MAX_PAGES + 1):
        html = get(LIST if n == 1 else f"{LIST}page/{n}/")
        if html is None:
            break
        new = [url for url, slug in DETAIL.findall(html) if slug not in SKIP_SLUGS and url not in seen]
        if not new:
            break
        for url in new:
            seen.add(url)
            pages.append(url)
    return pages


def main() -> int:
    today = date.today().isoformat()
    scraped = []
    for page in event_pages():
        html = get(page)
        if html is None:
            continue
        for ev in jsonld_events(html):
            start = iso_start(ev.get("startDate"))
            title = ev.get("name")
            if not start or not title or start[:10] < today:
                continue
            scraped.append(gig(CITY, VENUE, title, start, page, ticket_of(ev, page)))
    save_city(KEY, scraped, "Möysän Musaklubi")
    return 0 if scraped else 1


if __name__ == "__main__":
    sys.exit(main())
