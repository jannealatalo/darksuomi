#!/usr/bin/env python3
"""
Daily updates log: which gigs tonight's scrape found that weren't there before.

Run by the nightly job after the scrapers and genre tagging, before the data
is committed. It compares each city's events.json with the last nightly
data commit ("Nightly data update ...", or HEAD when there is none): a gig
whose id wasn't in that commit is new. Gigs added by hand during the day
(a new festival scraper run locally and pushed) so show up the next night.

  - frontend/data/updates.json gets a day entry (newest first, 120 days
    kept); a second run on the same day adds to that day's entry.
  - Only upcoming gigs the site shows by default (genres.shown_by_default)
    are listed; the others are just counted per city ("hidden").
  - New albums and EPs on the release radar (releases.json, compared the
    same way) go into the day entry's "releases", only ones out in the last
    RELEASE_DAYS days or still to come: the radar also picks up old albums
    when it first looks at a band. Releases go to /updates and the owner's
    email only, not to the newsletter or Discord.
  - With --mail-file, a plain-text email body for the owner is written there
    when there is something new, and with --markdown-file a Markdown one
    (gigs only) for the newsletter and Discord (send_updates_email.py sends
    them; a night with only new releases sends just the owner's email).

Usage:
  python changelog.py
  python changelog.py --mail-file new-gigs.txt
  python changelog.py --dry-run          # print, save nothing
"""

import argparse
import json
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import genres as g
from eventstore import CITIES, DATA_DIR, events_file

ROOT = Path(__file__).resolve().parent
UPDATES_FILE = DATA_DIR / "updates.json"
KEEP_DAYS = 120
RELEASES_FILE = DATA_DIR / "releases.json"
RELEASE_DAYS = 30
SITE = "https://www.darksuomi.fi"
CITY_NAMES = {"helsinki": "Helsinki, Espoo & Vantaa", "tampere": "Tampere", "oulu": "Oulu",
              "turku": "Turku"}
CITY_PATHS = {"helsinki": "/", "tampere": "/tampere", "oulu": "/oulu", "turku": "/turku"}


def baseline() -> str:
    """The last nightly data commit, or HEAD (the checkout needs the history:
    fetch-depth in nightly-scrape.yml)."""
    out = subprocess.run(["git", "log", "-1", "--format=%H", "--grep=^Nightly data update"],
                         cwd=ROOT, capture_output=True, text=True).stdout.strip()
    return out or "HEAD"


def committed_events(path: Path) -> list[dict] | None:
    """The file as in the last nightly commit; None when it isn't in git (yet)."""
    rel = path.relative_to(ROOT).as_posix()
    try:
        out = subprocess.run(["git", "show", f"{baseline()}:{rel}"], cwd=ROOT, check=True,
                             capture_output=True).stdout
    except subprocess.CalledProcessError:
        return None
    return json.loads(out.decode("utf-8"))


def new_gigs(city: str, config: dict, today: str) -> tuple[list[dict], int]:
    path = events_file(city)
    if not path.exists():
        return [], 0
    old = committed_events(path)
    if old is None:
        return [], 0  # a brand-new city file: everything would look new
    known = {e.get("id") for e in old}
    current = json.loads(path.read_text(encoding="utf-8"))
    shown, hidden = [], 0
    for e in current:
        if e.get("id") in known or e["date"][:10] < today:
            continue
        if not g.shown_by_default(e.get("genres") or [], config):
            hidden += 1
            continue
        gig = {"id": e["id"], "city": city, "artist": e["artist"], "venue": e["venue"],
               "place": e.get("city", ""), "date": e["date"],
               "genres": (e.get("genres") or [])[:3]}
        if e.get("status"):
            gig["status"] = e["status"]
        shown.append(gig)
    shown.sort(key=lambda x: x["date"])
    return shown, hidden


def new_releases(today: str) -> list[dict]:
    """Releases on the radar that weren't in the last commit, out in the
    last RELEASE_DAYS days or still to come."""
    if not RELEASES_FILE.exists():
        return []
    old = committed_events(RELEASES_FILE)
    if old is None:
        return []
    known = {r.get("id") for r in old.get("releases", [])}
    cutoff = (date.fromisoformat(today) - timedelta(days=RELEASE_DAYS)).isoformat()
    out = []
    for r in json.loads(RELEASES_FILE.read_text(encoding="utf-8")).get("releases", []):
        when = r.get("date") or ""
        # "2027" or "2027-03": compare as far as the date goes; a bare year
        # only counts when it's still to come.
        recent = when >= cutoff[:len(when)] if len(when) >= 7 else when > today[:4]
        if r.get("id") in known or not recent:
            continue
        out.append({"id": r["id"], "band": r.get("band", ""), "title": r.get("title", ""),
                    "type": r.get("type", ""), "date": when,
                    "genres": (r.get("genres") or [])[:3]})
    out.sort(key=lambda x: x["date"], reverse=True)
    return out


def release_day(iso: str) -> str:
    return fi_date(iso) if len(iso) == 10 else ".".join(reversed(iso.split("-")))


def fi_date(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{['Mon','Tue','Wed','Thu','Fri','Sat','Sun'][d.weekday()]} {d.day}.{d.month}.{d.year}"


def mail_body(day: str, gigs: list[dict], hidden: dict[str, int],
              releases: list[dict] = ()) -> str:
    news = []
    if gigs:
        news.append(f"{len(gigs)} new gig{'s' if len(gigs) != 1 else ''}")
    if releases:
        news.append(f"{len(releases)} new release{'s' if len(releases) != 1 else ''}")
    lines = [f"Dark Suomi: {' and '.join(news) or 'nothing new'} found on {fi_date(day)}", ""]
    for city in ("helsinki", *CITIES):
        mine = [x for x in gigs if x["city"] == city]
        if not mine:
            continue
        lines += [CITY_NAMES[city].upper(), ""]
        for x in mine:
            where = x["venue"] + (f", {x['place']}" if x["place"] not in ("", "Helsinki") else "")
            extra = f"  [{x['status']}]" if x.get("status") else ""
            lines.append(f"{fi_date(x['date'])}  {x['artist']}{extra}")
            lines.append(f"    {where} · {', '.join(x['genres'])}")
            lines.append(f"    {SITE}{CITY_PATHS[city]}#gig-{x['id']}")
        lines.append("")
    more = sum(hidden.values())
    if more:
        lines += [f"(+ {more} more not shown by the default genre filter)", ""]
    if releases:
        lines += ["NEW RELEASES", ""]
        for r in releases:
            lines.append(f"{release_day(r['date'])}  {r['band']} – {r['title']} ({r['type']})")
            if r["genres"]:
                lines.append(f"    {', '.join(r['genres'])}")
            lines.append(f"    {SITE}/releases#release-{r['id']}")
        lines.append("")
    lines += [f"All daily updates: {SITE}/updates"]
    return "\n".join(lines) + "\n"


def mail_markdown(day: str, gigs: list[dict], hidden: dict[str, int]) -> str:
    """The same list for the newsletter (Buttondown reads Markdown)."""
    lines = []
    for city in ("helsinki", *CITIES):
        mine = [x for x in gigs if x["city"] == city]
        if not mine:
            continue
        lines += [f"## {CITY_NAMES[city]}", ""]
        for x in mine:
            where = x["venue"] + (f", {x['place']}" if x["place"] not in ("", "Helsinki") else "")
            extra = f" **{x['status']}**" if x.get("status") else ""
            genres = f" · _{', '.join(x['genres'])}_" if x["genres"] else ""
            url = f"{SITE}{CITY_PATHS[city]}#gig-{x['id']}"
            lines.append(f"- {fi_date(x['date'])} **[{x['artist']}]({url})**{extra}  ")
            lines.append(f"  {where}{genres}")
        lines.append("")
    more = sum(hidden.values())
    if more:
        lines += [f"(+ {more} more not shown by the default genre filter)", ""]
    lines += [f"All daily updates: [{SITE}/updates]({SITE}/updates)"]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--mail-file", help="write an email body here when there are new gigs")
    parser.add_argument("--markdown-file", help="the same as Markdown, for the newsletter")
    parser.add_argument("--dry-run", action="store_true", help="print, save nothing")
    args = parser.parse_args()

    config = g.load_json(g.CONFIG_FILE, {})
    today = date.today().isoformat()
    gigs, hidden = [], {}
    for city in ("helsinki", *CITIES):
        shown, n_hidden = new_gigs(city, config, today)
        gigs += shown
        if n_hidden:
            hidden[city] = n_hidden
    releases = new_releases(today)
    print(f"✓ {len(gigs)} new gigs shown by default, {sum(hidden.values())} more hidden; "
          f"{len(releases)} new releases")
    if args.dry_run:
        print(mail_body(today, gigs, hidden, releases))
        return 0

    log = g.load_json(UPDATES_FILE, [])
    entry = next((d for d in log if d["day"] == today), None)
    if gigs or hidden or releases:
        if entry is None:
            entry = {"day": today, "gigs": [], "hidden": {}}
            log.append(entry)
        if releases:
            have = {r["id"] for r in entry.get("releases", [])}
            entry["releases"] = entry.get("releases", []) + [r for r in releases if r["id"] not in have]
        seen = {(x["city"], x["id"]) for x in entry["gigs"]}
        entry["gigs"] += [x for x in gigs if (x["city"], x["id"]) not in seen]
        entry["gigs"].sort(key=lambda x: x["date"])
        for city, n in hidden.items():
            entry["hidden"][city] = entry["hidden"].get(city, 0) + n
    cutoff = (date.today() - timedelta(days=KEEP_DAYS)).isoformat()
    log = sorted((d for d in log if d["day"] >= cutoff), key=lambda d: d["day"], reverse=True)
    with open(UPDATES_FILE, "w", encoding="utf-8") as f:
        json.dump(log, f, indent=2, ensure_ascii=False)
        f.write("\n")

    if args.mail_file and (gigs or releases):
        Path(args.mail_file).write_text(mail_body(today, gigs, hidden, releases), encoding="utf-8")
        print(f"✓ Email body written to {args.mail_file}")
    if args.markdown_file and gigs:
        Path(args.markdown_file).write_text(mail_markdown(today, gigs, hidden), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
