#!/usr/bin/env python3
"""
Jyväskylän Paviljonki (https://www.paviljonki.fi/tapahtumat/): the events list,
grouped by month. Only the events tagged "Konsertit" are kept. Each event page
gives the start time ("klo 19:00" or "Ovet 18:00"); without one the gig is
listed at midnight.

Usage:
  python scraper_jyvaskyla_paviljonki.py
"""

import html as htmllib
import re
import sys
from datetime import date

from citysites import MONTHS_FI, clean, get, gig, save_city

LIST = "https://www.paviljonki.fi/tapahtumat/"
MONTH_HEAD = re.compile(r'<h2 class="month_year">(.*?)</h2>', re.S)
ITEM = '<div class="event-list-item">'
DAY = re.compile(r'<div class="datebox__day"><span>(\d{1,2})</span>')
MONTH = re.compile(r'<div class="datebox__month">([^<]+)</div>')
TITLE = re.compile(r'<h2 class="event-details__title">\s*<a href="([^"]+)">(.*?)<img', re.S)
TAG = re.compile(r'<span class="tag-list-item">([^<]+)</span>')
CLOCK = re.compile(r"(?:klo|Klo|Ovet|ovet|alkaa|Alkaa)\s*(\d{1,2})[.:](\d{2})")
VENUE = "Jyväskylän Paviljonki"
CITY = "Jyväskylä"
KEY = "jyvaskyla"


def plain(fragment: str) -> str:
    return clean(htmllib.unescape(re.sub(r"<[^>]+>", " ", fragment)))


def items(page: str) -> list[tuple[int | None, str]]:
    """Each event in the list, with the year of the month heading above it."""
    found, year = [], None
    for chunk in re.split(r'(?=<h2 class="month_year">)', page):
        heading = MONTH_HEAD.match(chunk)
        if heading:
            y = re.search(r"(\d{4})", heading[1])
            year = int(y[1]) if y else year
        for part in chunk.split(ITEM)[1:]:
            found.append((year, part))
    return found


def clock_of(url: str) -> str | None:
    page = get(url)
    if page is None:
        return None
    m = CLOCK.search(page)
    return f"{int(m[1]):02d}:{m[2]}" if m else None


def main() -> int:
    page = get(LIST)
    if page is None:
        return 1
    today = date.today()
    scraped = []
    for year, part in items(page):
        day, month, title = DAY.search(part), MONTH.search(part), TITLE.search(part)
        tags = [plain(t) for t in TAG.findall(part)]
        if not (year and day and month and title) or "Konsertit" not in tags:
            continue
        m = MONTHS_FI.get(plain(month[1]).lower())
        try:
            when = date(year, m, int(day[1])) if m else None
        except ValueError:
            when = None
        if when is None or when < today:
            continue
        url = htmllib.unescape(title[1])
        clock = clock_of(url) or "00:00"
        scraped.append(gig(CITY, VENUE, plain(title[2]), f"{when.isoformat()}T{clock}:00", url, url))
    save_city(KEY, scraped, "Jyväskylän Paviljonki")
    return 0 if scraped else 1


if __name__ == "__main__":
    sys.exit(main())
