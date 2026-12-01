#!/usr/bin/env python3
"""
Band directory for Dark Suomi: every band with a gig, upcoming or past, with links to
their music on Spotify, Bandcamp, SoundCloud, Tidal, Apple Music, Deezer,
YouTube, Discogs, Metal Archives, homepage, Instagram, Facebook, X,
TikTok, Last.fm, Songkick, Bandsintown, Rate Your Music and Genius.

Links come from MusicBrainz ("url-rels": the official links the MusicBrainz
community has attached to an artist). If MusicBrainz has no Spotify link, an
exact-name artist search in the Dark Suomi Spotify app fills it in (capped
per run, shares that app's limit with playlists.py). Links that are still
missing are shown on the site as search links instead.

Bands on /festivals are in it too (frontend/data/festival-bands.json, with
the festivals' keys): genres.py --festivals has looked their names up.
Comedy, DJ and "entertainment" bills, and names nobody recognises, are left
out. Results: frontend/data/bands.json for Helsinki and
frontend/data/<city>/bands.json for the city sites (Tampere, Oulu, Turku). One run
covers all of them: a band playing in several cities is looked up once.
Each band is re-checked monthly.

Usage:
  python bands.py              # look up new / stale bands
  python bands.py --refresh    # re-check every band
  python bands.py --minutes 30 # a longer time budget (default 8 minutes)
"""

import argparse
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlparse

import requests

from genres import (USER_AGENT, _norm, clean_tags, load_json, musicbrainz_lookup,
                    parse_title, save_json)

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "frontend" / "data"
ARTISTS_FILE = DATA_DIR / "artists.json"
CONFIG_FILE = DATA_DIR / "genre-config.json"
CITY_KEYS = ("helsinki", "tampere", "oulu", "turku")
# /festivals acts get directory entries too (with the festival's key instead
# of gig ids), so the bands of Steelfest or Provinssi are in the directory.
FESTIVALS_FILE = DATA_DIR / "festivals.json"
FESTIVAL_BANDS_FILE = DATA_DIR / "festival-bands.json"


def bands_file(city: str) -> Path:
    return DATA_DIR / "bands.json" if city == "helsinki" else DATA_DIR / city / "bands.json"

RECHECK_DAYS = 30
MAX_MB_REQUESTS = 900        # ~15 min at 1 request/second
MAX_SPOTIFY_SEARCHES = 60    # shares the playlist app's daily limit
# Stop looking up after this long and save. Bands done so far get today's
# date and are skipped next time, so a slow night only delays the rest.
TIME_BUDGET_SECONDS = 8 * 60

# Gigs whose strongest genre is one of these are not band gigs.
NOT_BANDS = {"stand-up", "dj night", "viihde"}

_last_mb = 0.0
_mb_requests = 0


def mb_get(path: str, params: dict) -> dict | None:
    """MusicBrainz GET, at most 1 request/second."""
    global _last_mb, _mb_requests
    if _mb_requests >= MAX_MB_REQUESTS:
        raise RuntimeError("MusicBrainz request budget used")
    for attempt in range(3):
        wait = 1.1 - (time.time() - _last_mb)
        if wait > 0:
            time.sleep(wait)
        _last_mb = time.time()
        _mb_requests += 1
        resp = requests.get(f"https://musicbrainz.org/ws/2/{path}",
                            params={**params, "fmt": "json"},
                            headers={"User-Agent": USER_AGENT}, timeout=20)
        if resp.status_code == 503:
            time.sleep(3 + 2 * attempt)
            continue
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.json()
    return None


def classify(url: str, rel_type: str) -> str | None:
    """Which of our link kinds a MusicBrainz URL is, if any."""
    host = urlparse(url).netloc.lower().removeprefix("www.")
    if host == "open.spotify.com" and "/artist/" in url:
        return "spotify"
    if host.endswith("bandcamp.com"):
        return "bandcamp"
    if host == "soundcloud.com":
        return "soundcloud"
    if host.endswith("tidal.com"):
        return "tidal"
    if host == "music.apple.com":
        return "apple"
    if host == "deezer.com":
        return "deezer"
    if host == "youtube.com":
        return "youtube"
    if host == "discogs.com" and "/artist/" in url:
        return "discogs"
    if host == "metal-archives.com":
        return "metalArchives"
    if host == "instagram.com":
        return "instagram"
    if host in ("facebook.com", "m.facebook.com"):
        return "facebook"
    if host in ("twitter.com", "x.com", "mobile.twitter.com"):
        return "x"
    if host == "tiktok.com":
        return "tiktok"
    if host == "last.fm" or host.startswith("lastfm."):
        return "lastfm"
    if host == "songkick.com":
        return "songkick"
    if host == "bandsintown.com":
        return "bandsintown"
    if host == "rateyourmusic.com":
        return "rateYourMusic"
    if host == "genius.com":
        return "genius"
    if host.endswith("wikipedia.org"):
        return "wikipedia"
    if host == "wikidata.org":
        return "wikidata"  # used to find the Wikipedia page, not shown
    if rel_type == "official homepage":
        return "homepage"
    return None


def mb_links(mbid: str) -> dict:
    data = mb_get(f"artist/{mbid}", {"inc": "url-rels"}) or {}
    links: dict[str, str] = {}
    for rel in data.get("relations", []):
        if rel.get("ended"):
            continue
        url = rel.get("url", {}).get("resource", "")
        kind = classify(url, rel.get("type", ""))
        if kind and kind not in links:
            links[kind] = url
    return links


def add_wikipedia_links(bands: dict[str, dict]) -> int:
    """Fill links.wikipedia from Wikidata (English page, else Finnish)."""
    todo = {}
    for band in bands.values():
        links = band.get("links") or {}
        if links.get("wikidata") and not links.get("wikipedia"):
            qid = links["wikidata"].rstrip("/").rsplit("/", 1)[-1]
            if re.fullmatch(r"Q\d+", qid):
                todo.setdefault(qid, []).append(links)
    ids = list(todo)
    added = 0
    for i in range(0, len(ids), 50):  # the API takes up to 50 ids at once
        resp = requests.get("https://www.wikidata.org/w/api.php", params={
            "action": "wbgetentities", "ids": "|".join(ids[i:i + 50]),
            "props": "sitelinks/urls", "sitefilter": "enwiki|fiwiki", "format": "json",
        }, headers={"User-Agent": USER_AGENT}, timeout=30)
        resp.raise_for_status()
        for qid, entity in resp.json().get("entities", {}).items():
            sitelinks = entity.get("sitelinks", {})
            page = sitelinks.get("enwiki") or sitelinks.get("fiwiki")
            if page and page.get("url"):
                for links in todo.get(qid, []):
                    links["wikipedia"] = page["url"]
                    added += 1
        time.sleep(1)
    return added


class SpotifySearch:
    """Exact-name artist search with the Dark Suomi playlist app."""

    def __init__(self):
        self.client = None
        self.searches = 0
        try:
            from playlists import Spotify, RateLimited
            self.client, self.RateLimited = Spotify(), RateLimited
        except (SystemExit, Exception) as e:  # no credentials, or rate limited
            print(f"  (Spotify search unavailable: {e})")

    def artist_url(self, name: str) -> str | None:
        if not self.client or self.searches >= MAX_SPOTIFY_SEARCHES:
            return None
        self.searches += 1
        try:
            items = self.client.call("GET", "/search", params={
                "q": f'artist:"{name}"', "type": "artist", "limit": 5,
            })["artists"]["items"]
        except Exception as e:
            print(f"  ! Spotify search stopped: {e}")
            self.client = None
            return None
        for item in items:
            if _norm(item["name"]) == _norm(name):
                return item["external_urls"]["spotify"]
        return None


def band_names_by_event(events: list[dict], genre_cache: dict) -> dict[str, list[int]]:
    """Band name -> ids of their gigs (past ones too: the directory keeps
    every band that has played), skipping comedy/DJ/entertainment."""
    bands: dict[str, list[int]] = {}
    for event in events:
        genres = event.get("genres") or []
        if genres and genres[0] in NOT_BANDS:
            continue
        for name in event.get("artists") or []:
            # "Blues Pills & Graveyard" was looked up as two bands.
            entry = genre_cache.get(name, {})
            names = [name]
            if entry.get("source") == "notfound" and " & " in name:
                parts = [n.strip() for n in name.split(" & ")]
                # Only when the first part is known ("Kauko Röyhkä & Voimaeläin");
                # "Tähdet & Don" is one act, not some other "Don".
                if genre_cache.get(parts[0], {}).get("source") in ("lastfm", "musicbrainz"):
                    names = parts
            for n in names:
                if genre_cache.get(n, {}).get("source") in ("lastfm", "musicbrainz"):
                    bands.setdefault(n, []).append(event["id"])
    return bands


class _CaseInsensitive(dict):
    """Artist overrides, matched regardless of case ("HALOO HELSINKI!")."""

    def __init__(self, data: dict):
        super().__init__(data)
        self._folded = {k.casefold(): v for k, v in data.items()}

    def __contains__(self, name) -> bool:
        return name.casefold() in self._folded

    def __getitem__(self, name):
        return self._folded[name.casefold()]

    def get(self, name, default=None):
        return self._folded.get(name.casefold(), default)


def strip(entry: dict) -> dict:
    """A band's looked-up data without the per-file gig ids / festival keys."""
    return {k: v for k, v in entry.items() if k not in ("eventIds", "festivals")}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--refresh", action="store_true", help="re-check every band")
    parser.add_argument("--minutes", type=float, default=TIME_BUDGET_SECONDS / 60,
                        help="time budget for lookups (default %(default)s)")
    args = parser.parse_args()

    from eventstore import events_file
    genre_cache = load_json(ARTISTS_FILE, {})
    overrides = _CaseInsensitive(load_json(CONFIG_FILE, {}).get("artistOverrides", {}))
    # Band -> gig ids, per city (ids are only unique within a city).
    wanted_by_city: dict[str, dict[str, list[int]]] = {}
    old_by_city: dict[str, dict] = {}
    for city in CITY_KEYS:
        events = load_json(events_file(city), [])
        city_wanted = band_names_by_event(events, genre_cache)
        for event in events:  # hand-checked artists count as known
            for name in event.get("artists") or []:
                if name in overrides and event["id"] not in city_wanted.get(name, []):
                    city_wanted.setdefault(name, []).append(event["id"])
        wanted_by_city[city] = city_wanted
        old_by_city[city] = load_json(bands_file(city), {})

    # Festival acts: genres.py --festivals put the looked-up names in "artists".
    festival_wanted: dict[str, list[str]] = {}
    for fest in load_json(FESTIVALS_FILE, {}).get("festivals", []):
        for name in fest.get("artists") or []:
            known = genre_cache.get(name, {}).get("source") in ("lastfm", "musicbrainz")
            if known or name in overrides:
                festival_wanted.setdefault(name, []).append(fest["key"])
    old_by_city["festivals"] = load_json(FESTIVAL_BANDS_FILE, {})

    # Look each band up once: the freshest earlier result from any city.
    old: dict[str, dict] = {}
    for city_old in old_by_city.values():
        for name, entry in city_old.items():
            if entry.get("fetched", "") > old.get(name, {}).get("fetched", ""):
                old[name] = entry
    wanted: dict[str, list[int]] = {}
    for city_wanted in [*wanted_by_city.values(), festival_wanted]:
        for name in city_wanted:
            wanted.setdefault(name, [])

    stale = (date.today() - timedelta(days=RECHECK_DAYS)).isoformat()
    spotify = SpotifySearch()
    bands: dict[str, dict] = {}
    looked_up = 0
    deadline = time.monotonic() + args.minutes * 60
    try:
        for name in sorted(wanted, key=str.casefold):
            entry = dict(old.get(name, {}))
            # A hand-checked override wins over the looked-up artist, which
            # may be someone else with the same name ("OLGA" vs a Brazilian Olga).
            # Its "mbid" (when given) picks the right MusicBrainz artist too.
            genre_entry = ({"tags": overrides[name]["genres"], "mbid": overrides[name].get("mbid")}
                           if name in overrides else genre_cache.get(name, {}))
            # The same junk filter as the gig list ("seen live", joke tags).
            tags = genre_entry.get("tags", [])
            entry["genres"] = clean_tags([(t, len(tags) - i) for i, t in enumerate(tags)])[:3]
            # Last.fm / MusicBrainz spelling: "Amorphis", not "AMORPHIS".
            matched = genre_entry.get("matchedName") or name
            entry["display"] = matched if _norm(matched) == _norm(name) else name
            pinned = overrides.get(name, {}).get("mbid")
            if not args.refresh and entry.get("fetched", "") >= stale                     and (not pinned or pinned == entry.get("mbid")):
                bands[name] = entry
                continue
            if time.monotonic() > deadline:
                raise RuntimeError(f"time budget of {args.minutes:g} min used")

            mbid = genre_entry.get("mbid") or entry.get("mbid")
            if name in overrides and overrides[name].get("mbid"):
                mbid = overrides[name]["mbid"]
            if not mbid:
                found = musicbrainz_lookup(name, None)
                mbid = found.get("mbid") if found else None
            links = mb_links(mbid) if mbid else {}
            if "spotify" not in links:
                url = spotify.artist_url(name)
                if url:
                    links["spotify"] = url
            entry.update({"mbid": mbid, "links": links,
                          "fetched": date.today().isoformat()})
            bands[name] = entry
            looked_up += 1
            print(f"  {name}: {', '.join(links) or 'no links'}")
    except (RuntimeError, requests.RequestException) as e:
        # Out of time / request budget, or a lookup failed (a MusicBrainz
        # read timeout on 26.11.2026): save what is done, retry the rest later.
        print(f"  ! stopping early: {e}. Progress is saved.")
    finally:
        # Keep everything not reached yet as it was, whatever stopped the run:
        # saving only the bands looked up so far would empty the directory.
        for name in wanted:
            if name not in bands and name in old:
                bands[name] = dict(old[name])
        try:
            print(f"  Wikipedia links added: {add_wikipedia_links(bands)}")
        except requests.RequestException as e:
            print(f"  ! Wikipedia lookup failed: {e}")
        # Each city's file: its own bands, with its own gig ids.
        for city, city_wanted in wanted_by_city.items():
            city_bands = {name: {**strip(bands[name]), "eventIds": sorted(set(ids))}
                          for name, ids in city_wanted.items() if name in bands}
            path = bands_file(city)
            path.parent.mkdir(parents=True, exist_ok=True)
            save_json(path, dict(sorted(city_bands.items(), key=lambda kv: kv[0].casefold())))
            print(f"  {city}: {len(city_bands)} bands")
        fest_bands = {name: {**strip(bands[name]), "festivals": sorted(set(keys))}
                      for name, keys in festival_wanted.items() if name in bands}
        save_json(FESTIVAL_BANDS_FILE, dict(sorted(fest_bands.items(), key=lambda kv: kv[0].casefold())))
        print(f"  festivals: {len(fest_bands)} bands")

    with_links = sum(1 for b in bands.values() if b.get("links"))
    print(f"✓ {len(bands)} bands ({with_links} with links), {looked_up} looked up, "
          f"{_mb_requests} MusicBrainz requests, {spotify.searches} Spotify searches")
    return 0


if __name__ == "__main__":
    sys.exit(main())
