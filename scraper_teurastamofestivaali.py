#!/usr/bin/env python3
"""
Teurastamo Festivaali (https://teurastamofestivaali.fi/), the one-day block
party at Teurastamo, Kalasatama, Helsinki, in June.

The front page's hero headline gives the date ("LA 12.6.2027") and the
line-up section lists the announced acts as .line-up-section__element divs.
The festival becomes one gig titled "Teurastamo Festivaali 2027: Act, Act,
...". The line-up is mostly pop and indie, but the acts' tags (synthpop, indie,
punk) list it by default; venueDefault "rock" covers a line-up nobody has
tagged yet.

One page fetch per run, so it runs nightly.

Usage:
  python scraper_teurastamofestivaali.py
"""

import html
import re
import sys
from datetime import date

import requests
from bs4 import BeautifulSoup

from eventstore import load_events, merge, save_events

SITE = "https://teurastamofestivaali.fi/"
TICKETS = "https://www.lippu.fi/artist/teurastamofestivaali/"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; event-calendar-bot/1.0)"}
VENUE = "Teurastamo (Teurastamo Festivaali)"
CITY = "Helsinki"

DATE = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4})")


def main() -> int:
    try:
        resp = requests.get(SITE, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        resp.encoding = "utf-8"
    except requests.RequestException as e:
        print(f"✗ Could not fetch Teurastamo Festivaali: {e}")
        return 1
    soup = BeautifulSoup(resp.text, "html.parser")

    headline = soup.select_one(".hero-video__headline")
    m = DATE.search(headline.get_text(" ") if headline else "")
    if not m:
        print("✗ No festival date in the Teurastamo Festivaali headline; the layout probably changed")
        return 1
    d, mo, y = map(int, m.groups())
    day = date(y, mo, d)
    if day < date.today():
        print(f"✓ Teurastamo Festivaali {y} is over; nothing to add")
        return 0

    acts: list[str] = []
    for el in soup.select(".line-up-section__element"):
        name = " ".join(html.unescape(el.get_text(" ")).split())
        if name and len(name) < 80 and name not in acts:
            acts.append(name)
    print(f"✓ Teurastamo Festivaali {y} ({day:%d.%m.}): {len(acts)} acts announced")
    if not acts:
        return 0

    scraped = [{
        "artist": f"Teurastamo Festivaali {y}: {', '.join(acts)}",
        "venue": VENUE,
        "city": CITY,
        "date": f"{day.isoformat()}T14:00:00",
        "ticketUrl": TICKETS,
        "eventUrl": SITE,
        "venueDefault": "rock",
    }]
    events = load_events()
    added = merge(scraped, events)
    save_events(events)
    print(f"✓ Added {added} new festival day ({len(events)} events in total)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
