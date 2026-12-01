#!/usr/bin/env python3
"""
Flow Festival (https://www.flowfestival.com/), the three-day festival at
Suvilahti, Helsinki, in August.

The page title gives the dates ("Flow Festival - 13.-15.8.2027") and
/en/program/music/ lists the announced acts as <li class="artist-name"><a>
inside <section class="event-day" data-event-day-id="...">. Before the day
split is out, every act sits in one section with id -1; each festival day
then becomes one gig titled "Flow Festival 2027: Act, Act, ..." listing every
act, with a note saying so. When sections with other ids appear, the scraper
says so in the log: the day split needs a code change once its format is
known (as for Ankea Festival). The gigs carry fixedGenres, so they're
shown by default whatever the acts' tags say.

Two page fetches a night.

Usage:
  python scraper_flowfestival.py
"""

import html
import re
import sys
from datetime import date, timedelta

import requests
from bs4 import BeautifulSoup

from eventstore import load_events, merge, save_events

SITE = "https://www.flowfestival.com/en/"
PROGRAM = SITE + "program/music/"
TICKETS = SITE + "tickets/"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; event-calendar-bot/1.0)"}
VENUE = "Suvilahti (Flow Festival)"
CITY = "Helsinki"
NOTE = ("Day split not announced yet: every announced act is listed on all "
        "three days until Flow says who plays which day.")

DATES = re.compile(r"(\d{1,2})\.?\s*[–-]\s*(\d{1,2})\.(\d{1,2})\.(\d{4})")


def get(url: str) -> str:
    resp = requests.get(url, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    resp.encoding = "utf-8"
    return resp.text


def festival_days(page: str) -> list[date] | None:
    title = BeautifulSoup(page, "html.parser").title
    m = DATES.search(title.get_text(" ") if title else "")
    if not m:
        return None
    d1, d2, mo, y = map(int, m.groups())
    return [date(y, mo, d) for d in range(d1, d2 + 1)]


def announced_acts(page: str) -> tuple[list[str], bool]:
    """The acts in the page's order, and whether a day split has appeared."""
    soup = BeautifulSoup(page, "html.parser")
    acts: list[str] = []
    for a in soup.select("section.event-day li.artist-name a"):
        name = " ".join(html.unescape(a.get_text(" ")).split())
        if name and len(name) < 80 and name not in acts:  # cards and list repeat every act
            acts.append(name)
    split = any(s.get("data-event-day-id") not in (None, "-1")
                for s in soup.select("section.event-day"))
    return acts, split


def main() -> int:
    try:
        days = festival_days(get(SITE))
    except requests.RequestException as e:
        print(f"✗ Could not fetch Flow Festival: {e}")
        return 1
    if not days:
        print("✗ No festival dates in the Flow Festival page title; the layout probably changed")
        return 1
    year = days[0].year
    if days[-1] < date.today():
        print(f"✓ Flow Festival {year} is over; nothing to add")
        return 0
    try:
        acts, split = announced_acts(get(PROGRAM))
    except requests.RequestException as e:
        print(f"✗ Could not fetch the Flow program page: {e}")
        return 1
    print(f"✓ Flow Festival {year} ({days[0]:%d.%m.}–{days[-1]:%d.%m.}): {len(acts)} acts announced")
    if not acts:
        return 0
    if split:
        print("! The program page has day sections now; "
              "scraper_flowfestival.py still lists every act on every day")

    scraped = [{
        "artist": f"Flow Festival {year}: {', '.join(acts)}",
        "venue": VENUE,
        "city": CITY,
        "date": f"{day.isoformat()}T00:00:00",
        "ticketUrl": TICKETS,
        "eventUrl": f"{SITE}#{day.isoformat()}",
        "note": NOTE,
        # Listed by default on request, though the acts are mostly pop and
        # electronic ("indie" is a core genre, see genres.pick_genres()).
        "fixedGenres": ["indie", "electronic", "pop"],
    } for day in days]
    events = load_events()
    added = merge(scraped, events)
    save_events(events)
    print(f"✓ Added {added} new festival days ({len(events)} events in total)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
