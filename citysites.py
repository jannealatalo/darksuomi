"""
Shared helpers for the Jyväskylä, Kuopio and Lahti city sites (darksuomi.fi/jyvaskyla,
/kuopio, /lahti): frontend/data/<city>/events.json, one file per city, written by
the scraper_<city>_*.py venue scrapers. Several scrapers can share a city file:
each one merges its gigs into what is there.
"""

import html
import json
import re
import time

import requests

from eventstore import load_events, merge, save_events

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; event-calendar-bot/1.0)",
    "Accept-Language": "fi,en;q=0.8",
}
DELAY = 1.0  # seconds between page requests, to be polite to the venue sites

MONTHS_FI = {"tammikuu": 1, "helmikuu": 2, "maaliskuu": 3, "huhtikuu": 4, "toukokuu": 5,
             "kesäkuu": 6, "heinäkuu": 7, "elokuu": 8, "syyskuu": 9, "lokakuu": 10,
             "marraskuu": 11, "joulukuu": 12}

_LD = re.compile(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', re.S | re.I)


def get(url: str) -> str | None:
    """The page's text, or None when the site does not answer with a page."""
    time.sleep(DELAY)
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
    except requests.RequestException as e:
        print(f"  ! {url}: {e}")
        return None
    if resp.status_code != 200:
        print(f"  ! {url}: HTTP {resp.status_code}")
        return None
    resp.encoding = "utf-8"
    return resp.text


def clean(text: str | None) -> str:
    """Plain text: entities such as &amp; decoded, spaces collapsed."""
    return " ".join(html.unescape(text or "").replace("\xa0", " ").split())


def iso_start(value: str | None) -> str | None:
    """'2026-12-01T19:00:00+02:00' -> '2026-12-01T19:00:00'; a bare date gets midnight."""
    if not value:
        return None
    m = re.match(r"(\d{4}-\d{2}-\d{2})(?:[T ](\d{2}:\d{2})(?::\d{2})?)?", value)
    if not m:
        return None
    return f"{m[1]}T{m[2] or '00:00'}:00"


def jsonld_events(html: str) -> list[dict]:
    """Every schema.org Event in the page's JSON-LD blocks."""
    found = []
    for block in _LD.findall(html):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        items = data.get("@graph", [data]) if isinstance(data, dict) else data
        for item in items if isinstance(items, list) else []:
            kind = item.get("@type") if isinstance(item, dict) else None
            kinds = kind if isinstance(kind, list) else [kind]
            if any(k in ("Event", "MusicEvent") for k in kinds if k):
                found.append(item)
    return found


def ticket_of(event: dict, fallback: str) -> str:
    offers = event.get("offers")
    if isinstance(offers, list):
        offers = offers[0] if offers else None
    if isinstance(offers, dict) and offers.get("url"):
        return offers["url"]
    return event.get("url") or fallback


def location_name(event: dict) -> str:
    loc = event.get("location")
    if isinstance(loc, list):
        loc = loc[0] if loc else None
    if isinstance(loc, dict):
        return clean(loc.get("name"))
    return clean(loc) if isinstance(loc, str) else ""


def gig(city: str, venue: str, title: str, start: str, page_url: str,
        ticket_url: str | None = None, **extra) -> dict:
    e = {
        "artist": clean(title),
        "venue": venue,
        "city": city,
        "date": start,
        "ticketUrl": (ticket_url or page_url).strip(),
        "eventUrl": page_url.strip(),
    }
    e.update({k: v for k, v in extra.items() if v})
    return e


def save_city(city_key: str, scraped: list[dict], label: str) -> None:
    """Merge the scraped gigs into the city's events.json and save it."""
    events = load_events(city_key)
    added = merge(scraped, events)
    save_events(events, city_key)
    print(f"{label}: {len(scraped)} gigs found, {added} new in {city_key}/events.json")

