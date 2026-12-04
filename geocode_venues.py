#!/usr/bin/env python3
"""
Coordinates for the gig venues on the map (darksuomi.fi/map).

Each venue name the gig lists use gets a latitude and longitude, written to
frontend/data/venue-coords.json. A venue with a street address in
frontend/lib/venues.ts is looked up by that address; the rest by name and
city. A festival venue written "Bare name (Festival)" uses its bare name's
address when that has one ("Ääniwalli (Sonic Rites)" -> "Ääniwalli").

Uses OpenStreetMap's Nominatim geocoder, which asks for at most one request
per second and a result cache, so this is run by hand, for new venues only:
results already in the file are kept (use --refresh to look all of them up
again). Each result is printed for a check; those outside Finland are marked.

Usage:
  python geocode_venues.py
  python geocode_venues.py --refresh
"""

import argparse
import json
import re
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).parent
VENUES_TS = ROOT / "frontend" / "lib" / "venues.ts"
OUT = ROOT / "frontend" / "data" / "venue-coords.json"
GIG_LISTS = [
    ROOT / "frontend" / "data" / "events.json",
    ROOT / "frontend" / "data" / "tampere" / "events.json",
    ROOT / "frontend" / "data" / "oulu" / "events.json",
    ROOT / "frontend" / "data" / "turku" / "events.json",
]
NOMINATIM = "https://nominatim.openstreetmap.org/search"
# A descriptive client name, as the usage policy asks; no personal details.
HEADERS = {"User-Agent": "darksuomi-venue-map/1.0"}
DELAY = 1.1  # seconds between requests
# Finland, with some margin: anything outside is a wrong match.
FINLAND = {"south": 59.5, "north": 70.2, "west": 19.0, "east": 31.7}

ROW = re.compile(r'^\s+"?([^"\n:]+?)"?:\s*v\("([^"]*)", "([^"]*)", "([^"]*)"\)', re.M)


def venue_addresses() -> dict[str, tuple[str, str, str]]:
    """Venue name -> (street, postal code, city), from venues.ts."""
    return {name: (street, postal, city)
            for name, street, postal, city in ROW.findall(VENUES_TS.read_text(encoding="utf-8"))}


def gig_venues() -> dict[str, str]:
    """Every venue name in the city gig lists -> its city."""
    found: dict[str, str] = {}
    for path in GIG_LISTS:
        for event in json.loads(path.read_text(encoding="utf-8")):
            if "stand-up" in (event.get("genres") or []):
                continue
            found.setdefault(event["venue"], event["city"])
    return found


# Venues whose name is no good as a search: the query to use instead.
MANUAL_QUERIES = {
    "Hakametsän jäähallin piha-alue (Rokki Raikaa)": "Hakametsän jäähalli, Tampere, Finland",
    "Kaivopuisto (Kaivopuisto Blues)": "Kaivopuisto park, Helsinki, Finland",
    "Kuusisaari (Qstock)": "Kuusisaari, Oulu, Finland",
    "Uittamo (Metallivuori)": "Uittamon kansanpuisto, Turku, Finland",
}
# Results that name a town rather than a place: wrong for a venue.
TOWN_KINDS = {"boundary", "administrative", "city", "town", "municipality", "county", "state", "country"}


def search(query: str) -> list[dict]:
    time.sleep(DELAY)
    resp = requests.get(NOMINATIM, params={"q": query, "format": "jsonv2", "limit": 5},
                        headers=HEADERS, timeout=30)
    resp.raise_for_status()
    return resp.json()


def usable(hit: dict) -> bool:
    lat, lon = float(hit["lat"]), float(hit["lon"])
    return (hit.get("class") not in TOWN_KINDS and hit.get("type") not in TOWN_KINDS
            and inside_finland(lat, lon))


def locate(name: str, city: str, addresses: dict) -> tuple[dict | None, str]:
    """The best Nominatim hit for a venue, and the query that found it."""
    # "Fuusio/ Level 2" and "Ääniwalli (Sonic Rites)" use the bare name's address.
    bare = re.split(r" \(|/", name)[0].strip()
    address = addresses.get(name) or addresses.get(bare)
    queries = [MANUAL_QUERIES[name]] if name in MANUAL_QUERIES else []
    if address and address[0]:
        street, postal, town = address
        queries.append(f"{street}, {postal} {town}, Finland")
    queries.append(f"{bare}, {city}, Finland")
    for query in queries:
        for hit in search(query):
            if usable(hit):
                return hit, query
    return None, queries[-1]


def inside_finland(lat: float, lon: float) -> bool:
    return (FINLAND["south"] <= lat <= FINLAND["north"]
            and FINLAND["west"] <= lon <= FINLAND["east"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--refresh", action="store_true", help="look every venue up again")
    args = parser.parse_args()

    cached = {} if args.refresh or not OUT.exists() else json.loads(OUT.read_text(encoding="utf-8"))
    addresses = venue_addresses()
    todo = [(name, city) for name, city in sorted(gig_venues().items()) if name not in cached]
    print(f"{len(gig_venues())} venues; {len(todo)} to look up")

    for name, city in todo:
        hit, query = locate(name, city, addresses)
        if not hit:
            print(f"✗ {name}: nothing found for '{query}'")
            cached[name] = {"lat": None, "lon": None, "query": query, "display": None}
            continue
        lat, lon = float(hit["lat"]), float(hit["lon"])
        flag = "" if inside_finland(lat, lon) else "  !! outside Finland"
        print(f"✓ {name}: {hit['display_name'][:90]}{flag}")
        cached[name] = {"lat": round(lat, 5), "lon": round(lon, 5), "query": query,
                        "display": hit["display_name"]}

    OUT.write_text(json.dumps(dict(sorted(cached.items())), ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    located = sum(1 for v in cached.values() if v["lat"] is not None)
    print(f"saved {len(cached)} venues to {OUT.relative_to(ROOT)}: {located} with a place, "
          f"{len(cached) - located} without")
    return 0


if __name__ == "__main__":
    sys.exit(main())
