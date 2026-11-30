#!/usr/bin/env python3
"""
Nightly scraper health report, emailed to the owner only when there is
something to report:

  * every step of the nightly job that failed tonight (scraper crashed,
    site refused us, zero gigs found...), as noted by .github/step.sh in
    $RUNNER_TEMP/failed-steps.tsv, with its last error line; and
  * on Mondays, the venues with no new gig in QUIET_DAYS days: a scraper
    that still runs but quietly finds nothing new may have hit a changed
    page layout. (Stadiums and festivals can be quiet for months; that's
    why it's weekly and only a hint.)

"New gig" = the venue's highest event id grew (merge() gives each new gig
the next id). The last date that happened per venue is kept in
frontend/data/scraper-health.json, which the nightly job commits.
Seattle (the hidden experiment) is left out.

Email settings as for send_updates_email.py (SMTP_USERNAME, SMTP_PASSWORD,
MAIL_TO); without them the report is only printed and put in the run's
summary.

Usage:
  python scraper_health.py [failed-steps.tsv] [--monday]
"""

import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path

from eventstore import CITIES, DATA_DIR, load_events
from send_updates_email import send_smtp

STATE_FILE = DATA_DIR / "scraper-health.json"
# Each night's failed steps (the last RUN_NIGHTS), for darksuomi.fi/control.
RUNS_FILE = DATA_DIR / "scraper-runs.json"
RUN_NIGHTS = 14
QUIET_DAYS = 30


def failures(path: Path | None) -> list[tuple[str, str]]:
    if not path or not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        what, _, reason = line.partition("\t")
        if what and (what, reason) not in rows:
            rows.append((what, reason))
    return rows


def record_run(today: date, failed: list[tuple[str, str]]) -> None:
    """Tonight's failed steps into RUNS_FILE (a second run the same day replaces it)."""
    runs = json.loads(RUNS_FILE.read_text(encoding="utf-8")) if RUNS_FILE.exists() else {"nights": []}
    nights = [n for n in runs.get("nights", []) if n["date"] != today.isoformat()]
    nights.append({"date": today.isoformat(),
                   "failed": [{"step": what, "reason": reason} for what, reason in failed]})
    nights = sorted(nights, key=lambda n: n["date"])[-RUN_NIGHTS:]
    RUNS_FILE.write_text(json.dumps({"nights": nights}, indent=2, ensure_ascii=False) + "\n",
                         encoding="utf-8")


def quiet_venues(today: date) -> list[str]:
    """Update the per-venue state and return the venues quiet too long."""
    state = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.exists() else {}
    quiet = []
    for city in (None, *CITIES):
        top: dict[str, int] = {}
        upcoming: dict[str, int] = {}
        for e in load_events(city):
            v = e.get("venue") or "?"
            top[v] = max(top.get(v, 0), e.get("id", 0))
            if e.get("date", "")[:10] >= today.isoformat():
                upcoming[v] = upcoming.get(v, 0) + 1
        for venue, max_id in top.items():
            key = f"{city or 'helsinki'}/{venue}"
            seen = state.get(key)
            if not seen or max_id > seen["maxId"]:
                state[key] = {"maxId": max_id, "lastNew": today.isoformat()}
                continue
            days = (today - date.fromisoformat(seen["lastNew"])).days
            if days >= QUIET_DAYS:
                quiet.append(f"{key}: no new gig in {days} days, "
                             f"{upcoming.get(venue, 0)} upcoming listed")
    STATE_FILE.write_text(json.dumps(dict(sorted(state.items())), indent=2,
                                     ensure_ascii=False) + "\n", encoding="utf-8")
    return sorted(quiet)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("failed", nargs="?", type=Path,
                        help="failed-steps.tsv written by .github/step.sh")
    parser.add_argument("--monday", action="store_true",
                        help="also report quiet venues (default: only on Mondays)")
    parser.add_argument("--dry-run", action="store_true", help="print, don't email")
    args = parser.parse_args()

    today = date.today()
    failed = failures(args.failed)
    if not args.dry_run:
        record_run(today, failed)
    quiet = quiet_venues(today)  # keeps the state current every night
    if not (args.monday or today.weekday() == 0):
        quiet = []

    if not failed and not quiet:
        print("✓ All nightly steps ran; nothing to report")
        return 0

    parts = []
    if failed:
        parts.append(f"Failed tonight ({len(failed)}):")
        parts += [f"  - {what}: {reason}" for what, reason in failed]
        parts.append("That venue keeps yesterday's gigs until its scraper works again.")
    if quiet:
        parts.append("")
        parts.append(f"Venues with no new gig in {QUIET_DAYS}+ days (check the site "
                     "if this looks wrong; arenas and festivals are often just quiet):")
        parts += [f"  - {q}" for q in quiet]
    run = os.environ.get("GITHUB_RUN_ID")
    if run:
        repo = os.environ.get("GITHUB_REPOSITORY", "")
        parts += ["", f"Run log: https://github.com/{repo}/actions/runs/{run}"]

    bits = []
    if failed:
        bits.append(f"{len(failed)} failed step{'s' if len(failed) > 1 else ''}")
    if quiet:
        bits.append(f"{len(quiet)} quiet venue{'s' if len(quiet) > 1 else ''}")
    body = f"Dark Suomi scraper health: {', '.join(bits)}\n\n" + "\n".join(parts) + "\n"
    print(body)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("```\n" + body + "```\n")
    if not args.dry_run:
        send_smtp(body)
    return 0


if __name__ == "__main__":
    sys.exit(main())
