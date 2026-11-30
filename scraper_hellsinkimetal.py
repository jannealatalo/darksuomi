#!/usr/bin/env python3
"""
Hellsinki Metal Festival (https://hellsinkimetalfestival.fi/), the two-day
metal festival at Nordis (the Helsingin Jäähalli area) in August.

The bands are announced in news posts ("ensimmäinen artistijulkaisu"), each
listing the new names as bold lines. The site's own performer pages
(/wp-json/wp/v2/esiintyjat) still hold the previous year, so the news posts
are the source: every Finnish post published after the previous festival is
read through the WordPress REST API (/wp-json/wp/v2/ajankohtaista).

The festival dates come from the info page ("6–7 Elokuu 2027"). Each day
becomes one gig titled "Hellsinki Metal Festival 2027: Band, Band, ...", as
for Tuska, so genres.py, setlists.py and bands.py work per band. Until the
festival says who plays which day, both days list every announced band, with
a note saying so. When a post looks like it gives the day split, the scraper
says so in the log; that part needs a code change once its format is known.

Usage:
  python scraper_hellsinkimetal.py
"""

import html
import re
import sys
from datetime import date

import requests
from bs4 import BeautifulSoup

from eventstore import load_events, merge, save_events

SITE = "https://hellsinkimetalfestival.fi"
NEWS_API = f"{SITE}/wp-json/wp/v2/ajankohtaista"
INFO_PAGE = f"{SITE}/festivaali-info/"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; event-calendar-bot/1.0)"}
VENUE = "Nordis (Hellsinki Metal Festival)"
CITY = "Helsinki"
NOTE = ("Day split not announced yet: every announced band is listed on both "
        "days until the festival says who plays which day.")

MONTHS = {"tammikuu": 1, "helmikuu": 2, "maaliskuu": 3, "huhtikuu": 4,
          "toukokuu": 5, "kesäkuu": 6, "heinäkuu": 7, "elokuu": 8,
          "syyskuu": 9, "lokakuu": 10, "marraskuu": 11, "joulukuu": 12}
DATES = re.compile(r"(\d{1,2})\s*[–-]\s*(\d{1,2})\.?\s+([A-Za-zäö]+?)(?:ta)?\s+(\d{4})", re.I)
# Words that mark a post as giving the day-by-day line-up.
DAY_SPLIT = re.compile(r"päiväkohtai|artistijako|day[- ]by[- ]day|running order|aikataulu", re.I)

# Typos and names that don't look up as written.
NAME_FIXES = {
    "mantas & abanddon venom": "Venom (Mantas & Abaddon)",
    "mantas & abaddon venom": "Venom (Mantas & Abaddon)",
}


def nice_name(name: str) -> str:
    """'BLOODRED HOURGLASS' -> 'Bloodred Hourglass'; mixed-case words kept."""
    name = " ".join(html.unescape(name).split())
    if name.casefold() in NAME_FIXES:
        return NAME_FIXES[name.casefold()]
    return " ".join(w.capitalize() if w.isupper() and len(w) > 3 else w
                    for w in name.split(" "))


def festival_days() -> tuple[date, date] | None:
    resp = requests.get(INFO_PAGE, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    resp.encoding = "utf-8"
    text = " ".join(BeautifulSoup(resp.text, "html.parser").get_text(" ").split())
    m = DATES.search(text)
    if not m:
        return None
    d1, d2, month, year = m.groups()
    mo = MONTHS.get(month.casefold()) or MONTHS.get(month.casefold() + "u")
    if not mo:
        return None
    return date(int(year), mo, int(d1)), date(int(year), mo, int(d2))


def announced_bands(since: str) -> tuple[list[str], bool]:
    """Bands from the Finnish news posts published after `since`, and whether
    any of them looks like it gives the day split."""
    resp = requests.get(NEWS_API, headers=HEADERS, timeout=30,
                        params={"per_page": 50, "after": since,
                                "_fields": "date,link,title"})
    resp.raise_for_status()
    bands: list[str] = []
    split = False
    for post in sorted(resp.json(), key=lambda p: p["date"]):
        if "/en/" in post["link"]:
            continue  # the English copy of the same post
        # The API leaves the text out (Elementor pages), so read the page.
        page = requests.get(post["link"], headers=HEADERS, timeout=30)
        page.raise_for_status()
        page.encoding = "utf-8"
        body = BeautifulSoup(page.text, "html.parser")
        for el in body(["header", "footer", "nav", "script", "style"]):
            el.decompose()
        if DAY_SPLIT.search(post["title"]["rendered"] + " " + body.get_text(" ")):
            split = True
        for strong in body.select("p strong, p b"):
            # Only paragraphs of bold names separated by line breaks.
            if not strong.find_parent("p").find("br"):
                continue
            name = nice_name(strong.get_text(" "))
            if name and len(name) < 80 and name not in bands:
                bands.append(name)
    return bands, split


def main() -> int:
    try:
        days = festival_days()
    except requests.RequestException as e:
        print(f"✗ Could not fetch the festival info page: {e}")
        return 1
    if not days:
        print("✗ No festival dates found on the info page; the layout probably changed")
        return 1
    first, last = days
    if last < date.today():
        print(f"✓ Hellsinki Metal Festival {first.year} is over; nothing to add")
        return 0
    # Posts after the previous festival (mid-August the year before).
    since = f"{first.year - 1}-08-20T00:00:00"
    try:
        bands, split = announced_bands(since)
    except requests.RequestException as e:
        print(f"✗ Could not fetch the festival news: {e}")
        return 1
    print(f"✓ Hellsinki Metal Festival {first.year} ({first:%d.%m.}–{last:%d.%m.}): "
          f"{len(bands)} bands announced")
    if not bands:
        return 0
    if split:
        print("! A news post seems to give the day-by-day line-up; "
              "scraper_hellsinkimetal.py still lists every band on both days")

    scraped = []
    day = first
    while day <= last:
        scraped.append({
            "artist": f"Hellsinki Metal Festival {first.year}: {', '.join(bands)}",
            "venue": VENUE,
            "city": CITY,
            "date": f"{day.isoformat()}T00:00:00",
            "ticketUrl": SITE + "/",
            "eventUrl": f"{INFO_PAGE}#{day.isoformat()}",
            "venueDefault": "metal",
            "note": NOTE,
        })
        day = date.fromordinal(day.toordinal() + 1)

    events = load_events()
    added = merge(scraped, events)
    save_events(events)
    print(f"✓ Added {added} new festival days ({len(events)} events in total)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
