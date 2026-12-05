#!/usr/bin/env python3
"""
Tanssisali Lutakko, Jyväskylä (https://lutakko.fi/): the club's gigs as the
home page's event cards list them: date, title, doors time and the Jelmu ticket
link. Paviljonki's cards on the same page are left to
scraper_jyvaskyla_paviljonki.py.

Usage:
  python scraper_jyvaskyla_lutakko.py
"""

import html as htmllib
import re
import sys

from citysites import clean, get, gig, save_city

HOME = "https://lutakko.fi/"
CARD = re.compile(r'<article class="event-card"[^>]*>(.*?)</article>', re.S)
DATE = re.compile(r'<time datetime="(\d{4}-\d{2}-\d{2})"')
TITLE = re.compile(r'<h3><a href="([^"]+)">(.*?)</a></h3>', re.S)
META = re.compile(r'<div class="event-meta">(.*?)</div>', re.S)
SOURCE = re.compile(r'<span class="source">(.*?)</span>', re.S)
DOORS = re.compile(r"Ovet\s*(\d{1,2})[.:](\d{2})")
VENUE = "Tanssisali Lutakko"
CITY = "Jyväskylä"
KEY = "jyvaskyla"


def plain(fragment: str) -> str:
    return clean(htmllib.unescape(re.sub(r"<[^>]+>", " ", fragment)))


def main() -> int:
    html = get(HOME)
    if html is None:
        return 1
    scraped = []
    for card in CARD.findall(html):
        source = SOURCE.search(card)
        if not source or plain(source[1]) != VENUE:
            continue
        date_m, title = DATE.search(card), TITLE.search(card)
        if not date_m or not title:
            continue
        url = htmllib.unescape(title[1])
        meta = META.search(card)
        doors = None
        if meta:
            d = DOORS.search(htmllib.unescape(meta[1]))
            doors = f"{int(d[1]):02d}:{d[2]}" if d else None
        start = f"{date_m[1]}T{doors or '00:00'}:00"
        scraped.append(gig(CITY, VENUE, plain(title[2]), start, url, url,
                           doors=doors, venueDefault="rock"))
    save_city(KEY, scraped, "Lutakko")
    return 0 if scraped else 1


if __name__ == "__main__":
    sys.exit(main())
