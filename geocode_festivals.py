#!/usr/bin/env python3
"""
Coordinates for the festivals on the map (darksuomi.fi/map).

Each upcoming festival in frontend/data/festivals.json gets a latitude and
longitude, written to frontend/data/festival-coords.json, looked up by its
place and city with the same Nominatim search as geocode_venues.py (one
request per second; results already in the file are kept).

Some places are no good as a search ("venue TBA", "private venue", a
place written with a "&" or a comma list): those have a query of their own,
or are left without a place. Results are printed for a check.

Usage:
  python geocode_festivals.py
  python geocode_festivals.py --refresh
"""

import argparse
import json
import sys
from pathlib import Path

from geocode_venues import DELAY, inside_finland, search, usable

ROOT = Path(__file__).parent
FESTIVALS = ROOT / "frontend" / "data" / "festivals.json"
OUT = ROOT / "frontend" / "data" / "festival-coords.json"

# Places that are no good as a search, with the query to use instead.
MANUAL_QUERIES = {
    "humppa": "Lappeenrannan linnoitus, Lappeenranta, Finland",
    "saimaapunk": "Lappeenrannan linnoitus, Lappeenranta, Finland",
    "ruossirock": "Vinhan kirjakauppa, Ruovesi, Finland",
    "vauhtiajot": "Kirkkokatu, Seinäjoki, Finland",
    "dbtl": "Tuomiokirkkotori, Turku, Finland",
    "metallivuori": "Uittamon kansanpuisto, Turku, Finland",
    "tapiola": "Säterinpuistontie 1, Espoo, Finland",
    "kaivopuistoblues": "Kaivopuisto park, Helsinki, Finland",
    "provinssi": "Törnävänsaari, Seinäjoki, Finland",
    "ankea": "Enqvistinkatu, Tampere, Finland",
    "madnessanddeath": "Sawohouse, Kuopio, Finland",
    "aitoo": "Aitoo, Pälkäne, Finland",
    "karjurock": "Nopperla, Uusikaupunki, Finland",
    "kesamosso": "Hämeenkatu 16, Lahti, Finland",
    "tammerfest": "Ratina, Tampere, Finland",
    "harshways": "Kauppatori, Turku, Finland",
}
# Places OpenStreetMap doesn't have as a building or park: the nearest district or town is used,
# and the entry is marked "approximate" in the output.
APPROXIMATE = {
    "pieksfest": "Pieksämäki, Finland",
    "provinssi": "Törnävä, Seinäjoki, Finland",
    "porijazz": "Kirjurinluoto, Pori, Finland",
    "puska": "Malmin lentokenttä, Helsinki, Finland",
}
# Places that aren't a place yet, or a whole town rather than a site: no query at all.
NO_PLACE_YET = ("TBA", "private venue", "city centre")


def query_for(fest: dict) -> str | None:
    if fest["key"] in MANUAL_QUERIES:
        return MANUAL_QUERIES[fest["key"]]
    place = fest["place"]
    if any(word in place for word in NO_PLACE_YET):
        return None
    # "Linnoitus (the fortress)" -> "Linnoitus"; "Lokalahti, Nopperla" -> "Lokalahti"
    bare = place.split(" (")[0].split(",")[0].strip()
    return f"{bare}, {fest['city']}, Finland"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--refresh", action="store_true", help="look every festival up again")
    args = parser.parse_args()

    cached = {} if args.refresh or not OUT.exists() else json.loads(OUT.read_text(encoding="utf-8"))
    festivals = json.loads(FESTIVALS.read_text(encoding="utf-8"))["festivals"]
    todo = [f for f in festivals if not f.get("past") and f["key"] not in cached]
    print(f"{len(festivals)} festivals; {len(todo)} to look up")

    for fest in todo:
        approximate = fest["key"] in APPROXIMATE
        query = APPROXIMATE.get(fest["key"]) or query_for(fest)
        if query is None:
            print(f"- {fest['name']}: no place yet ('{fest['place']}')")
            cached[fest["key"]] = {"lat": None, "lon": None, "query": None, "display": None}
            continue
        hit = None
        for hit_candidate in search(query):
            # An approximate place takes the first Finnish result, even a district or town.
            if (inside_finland(float(hit_candidate["lat"]), float(hit_candidate["lon"]))
                    if approximate else usable(hit_candidate)):
                hit = hit_candidate
                break
        if hit is None:
            print(f"✗ {fest['name']}: nothing usable for '{query}'")
            cached[fest["key"]] = {"lat": None, "lon": None, "query": query, "display": None}
            continue
        lat, lon = float(hit["lat"]), float(hit["lon"])
        flag = "" if inside_finland(lat, lon) else "  !! outside Finland"
        note = "  (approximate)" if approximate else ""
        print(f"✓ {fest['name']}: {hit['display_name'][:90]}{flag}{note}")
        cached[fest["key"]] = {"lat": round(lat, 5), "lon": round(lon, 5), "query": query,
                               "display": hit["display_name"], "approximate": approximate}

    OUT.write_text(json.dumps(dict(sorted(cached.items())), ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    located = sum(1 for v in cached.values() if v["lat"] is not None)
    print(f"saved {len(cached)} festivals to {OUT.relative_to(ROOT)}: {located} with a place, "
          f"{len(cached) - located} without")
    return 0


if __name__ == "__main__":
    sys.exit(main())
