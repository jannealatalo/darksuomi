#!/usr/bin/env python3
"""
Scraper for Tulisuudelma (https://tulisuudelma.fi/), the club in Original
Sokos Hotel Vantaa, Tikkurila. The front page lists the coming nights:

  <div class="event-item">
    <div class="date"><div class="weekday">Pe</div>04.12.26</div>
    <h3>Popeda</h3>
    <div class="summary"><p>Suomirock Viikonloppu Vol 3. <br>Liput alk. 30€</p></div>
    <a class="nappi" href="https://www.lippu.fi/artist/tulisuudelma/">Osta liput</a>

Most nights are dance, iskelmä and DJ nights; a few are suomirock gigs
(Popeda, Kotiteollisuus, Uniklubi...). So, as for Kuudes Linja, only gigs
whose genres fit Dark Suomi are kept (genres.keep_fitting). There are no
pages per gig: the ticket link is the club's Lippu.fi page.

Times: Friday and Saturday doors 22:00, show 23:30; other nights say
"Ovet klo 18.15" in the summary.

Usage:
  python scraper_tulisuudelma.py
  python scraper_tulisuudelma.py --all   # print every gig with its genres, save nothing
"""

import argparse
import re
import sys
from datetime import date

import requests
from bs4 import BeautifulSoup

import genres as g
from eventstore import load_events, merge, save_events

LIST_URL = "https://tulisuudelma.fi/"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; event-calendar-bot/1.0)"}
VENUE = "Tulisuudelma"
CITY = "Vantaa"

DAY = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{2,4})")
DOORS = re.compile(r"ovet\s+(?:klo\s+)?(\d{1,2})[:.](\d{2})", re.I)
EUROS = re.compile(r"(\d+(?:,\d+)?)\s*(?:€|&euro;|e\b)", re.I)
# Club nights, not gigs: no point looking them up.
NOT_A_GIG = re.compile(r"\bdj\b|disco|sinkkubileet|takeover|ysäri|bileet|tanssit|"
                       r"experience$|joululounas", re.I)


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.casefold()).strip("-")


def parse(page_html: str, today: date) -> list[dict]:
    gigs = []
    for item in BeautifulSoup(page_html, "html.parser").select(".event-item"):
        date_el, title_el = item.select_one(".date"), item.select_one("h3")
        if not (date_el and title_el):
            continue
        m = DAY.search(date_el.get_text(" "))
        if not m:
            continue
        d, mo, y = map(int, m.groups())
        try:
            day = date(2000 + y if y < 100 else y, mo, d)
        except ValueError:
            continue
        if day < today:
            continue
        title = " ".join(title_el.get_text().split())
        if NOT_A_GIG.search(title):
            continue
        summary_el = item.select_one(".summary")
        summary = " ".join(summary_el.get_text(" ").split()) if summary_el else ""
        doors = DOORS.search(summary)
        if doors:
            hour, minute = int(doors.group(1)), int(doors.group(2))
        else:
            hour, minute = 22, 0  # Fri & Sat: doors 22:00, show 23:30
        ticket = item.select_one("a.nappi")
        event = {
            "artist": title,
            "venue": VENUE,
            "city": CITY,
            "date": f"{day.isoformat()}T{hour:02d}:{minute:02d}:00",
            "ticketUrl": (ticket.get("href") if ticket else None) or LIST_URL,
            "eventUrl": f"{LIST_URL}#{day.isoformat()}-{slug(title)}",
            "doors": f"{hour:02d}:{minute:02d}",
        }
        amounts = [float(a.replace(",", ".")) for a in EUROS.findall(summary)]
        if amounts:
            low = min(amounts)
            event["price"] = f"{low:g} €".replace(".", ",")
        if re.search(r"loppuunmyyty|sold out", summary + title, re.I):
            event["status"] = "sold out"
        if re.search(r"\bperuttu\b|cancell?ed", summary + title, re.I):
            event["status"] = "cancelled"
        gigs.append(event)
    return gigs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--all", action="store_true",
                        help="print every gig and whether it's kept; save nothing")
    args = parser.parse_args()

    try:
        resp = requests.get(LIST_URL, headers=HEADERS, timeout=30)
        resp.raise_for_status()
    except requests.RequestException as e:
        print(f"✗ Could not fetch {VENUE}: {e}")
        return 1
    resp.encoding = "utf-8"
    gigs = parse(resp.text, date.today())
    print(f"✓ Found {len(gigs)} upcoming gigs at {VENUE} (club nights left out)")
    if not gigs:
        return 1  # the page layout probably changed; fail loudly

    kept = g.keep_fitting(gigs, args.all)
    if args.all:
        return 0
    events = load_events()
    added = merge(kept, events)
    save_events(events)
    print(f"✓ Kept {len(kept)} gigs that fit Dark Suomi; added {added} new "
          f"({len(events)} events in total)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
