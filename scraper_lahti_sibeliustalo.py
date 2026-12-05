#!/usr/bin/env python3
"""
Sibelius-talo, Lahti (https://www.sibeliustalo.fi/tapahtumakalenteri/): the
concert hall's calendar. Each event is listed as schema.org data (start, hall,
ticket link), so no event page has to be read. Finlandia-klubi, the hall's
club room, is listed under its own name.

Usage:
  python scraper_lahti_sibeliustalo.py
"""

import sys

from citysites import get, gig, jsonld_events, iso_start, location_name, save_city, ticket_of

CALENDAR = "https://www.sibeliustalo.fi/tapahtumakalenteri/"
CITY = "Lahti"
KEY = "lahti"


def venue_of(hall: str) -> str:
    return "Finlandia-klubi" if "finlandia" in hall.casefold() else "Sibelius-talo"


def main() -> int:
    html = get(CALENDAR)
    if html is None:
        return 1
    scraped = []
    for ev in jsonld_events(html):
        start = iso_start(ev.get("startDate"))
        title = ev.get("name")
        if not start or not title:
            continue
        ticket = ticket_of(ev, CALENDAR)
        page = ev.get("url") or ticket
        scraped.append(gig(CITY, venue_of(location_name(ev)), title, start, page, ticket))
    save_city(KEY, scraped, "Sibelius-talo")
    return 0 if scraped else 1


if __name__ == "__main__":
    sys.exit(main())
