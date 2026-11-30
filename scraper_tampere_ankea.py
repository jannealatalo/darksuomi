#!/usr/bin/env python3
"""
Ankea Festival (https://ankeafestival.com/), the two-day post-metal / prog /
dark music festival at Hiedanranta, Tampere, in June.

The front page title gives the dates ("ANKEA FESTIVAL / 18.-19.6.2027 @
Hiedanranta, Tampere") and /artists/ lists the announced bands as <h2>
headings. As for Hellsinki Metal Festival, each day becomes one gig
titled "Ankea Festival 2027: Band, Band, ...", and until the festival says
who plays which day, both days list every band with a note saying so. If
the artists page starts naming weekdays, the scraper says so in the log;
the day split then needs a code change once its format is known.

One page fetch or two per run, so it runs nightly with the other Tampere
scrapers.

Usage:
  python scraper_tampere_ankea.py
"""

import html
import re
import sys
from datetime import date, timedelta

import requests
from bs4 import BeautifulSoup

from eventstore import load_events, merge, save_events

SITE = "https://ankeafestival.com/"
ARTISTS = SITE + "artists/"
TICKETS = SITE + "tickets/"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; event-calendar-bot/1.0)"}
STORE = "tampere"
VENUE = "Hiedanranta (Ankea Festival)"
CITY = "Tampere"
NOTE = ("Day split not announced yet: every announced band is listed on both "
        "days until the festival says who plays which day.")

DATES = re.compile(r"(\d{1,2})\.?\s*[–-]\s*(\d{1,2})\.(\d{1,2})\.(\d{4})")
DAY_SPLIT = re.compile(r"\b(perjantai|lauantai|sunnuntai|friday|saturday|sunday|"
                       r"running order|aikataulu|timetable)\b", re.I)


def get(url: str) -> str:
    resp = requests.get(url, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    resp.encoding = "utf-8"
    return resp.text


def festival_days(page: str) -> tuple[date, date] | None:
    text = " ".join(BeautifulSoup(page, "html.parser").get_text(" ").split())
    m = DATES.search(text)
    if not m:
        return None
    d1, d2, mo, y = map(int, m.groups())
    return date(y, mo, d1), date(y, mo, d2)


def announced_bands(page: str) -> tuple[list[str], bool]:
    soup = BeautifulSoup(page, "html.parser")
    for el in soup(["header", "footer", "nav", "script", "style"]):
        el.decompose()
    bands: list[str] = []
    for h in soup.select("h2"):
        # Each band is a linked picture plus its name as a heading.
        link = h.find_previous("a", href=True)
        if not (link and link["href"].startswith(ARTISTS) and link["href"] != ARTISTS):
            continue
        name = " ".join(html.unescape(h.get_text(" ")).split())
        if name and len(name) < 80 and name not in bands:
            bands.append(name)
    return bands, bool(DAY_SPLIT.search(soup.get_text(" ")))


def main() -> int:
    try:
        days = festival_days(get(SITE))
    except requests.RequestException as e:
        print(f"✗ Could not fetch Ankea Festival: {e}")
        return 1
    if not days:
        print("✗ No festival dates on the Ankea front page; the layout probably changed")
        return 1
    first, last = days
    if last < date.today():
        print(f"✓ Ankea Festival {first.year} is over; nothing to add")
        return 0
    try:
        bands, split = announced_bands(get(ARTISTS))
    except requests.RequestException as e:
        print(f"✗ Could not fetch the Ankea artists page: {e}")
        return 1
    print(f"✓ Ankea Festival {first.year} ({first:%d.%m.}–{last:%d.%m.}): "
          f"{len(bands)} bands announced")
    if not bands:
        return 0
    if split:
        print("! The artists page mentions weekdays or a timetable; "
              "scraper_tampere_ankea.py still lists every band on both days")

    scraped = []
    day = first
    while day <= last:
        scraped.append({
            "artist": f"Ankea Festival {first.year}: {', '.join(bands)}",
            "venue": VENUE,
            "city": CITY,
            "date": f"{day.isoformat()}T00:00:00",
            "ticketUrl": TICKETS,
            "eventUrl": f"{SITE}#{day.isoformat()}",
            "venueDefault": "metal",
            "note": NOTE,
        })
        day += timedelta(days=1)

    events = load_events(STORE)
    added = merge(scraped, events)
    save_events(events, STORE)
    print(f"✓ Added {added} new festival days ({len(events)} events in total)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
