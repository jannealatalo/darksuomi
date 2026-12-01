#!/usr/bin/env python3
"""
Ruisrock (https://ruisrock.fi/), the three-day festival in Ruissalo's
Kansanpuisto, Turku, in July.

The English front page gives the dates ("on July 9-11, 2027"). /en/artists/
lists the announced acts as <li class="artist" data-dates='["2027-07-11"]'>
with the name in an <h3>. An act whose date falls inside the festival plays
that day; acts not yet given a day carry a placeholder date outside it (the
day before the festival in 2027). Each festival day becomes one gig titled
"Ruisrock 2027: Act, Act, ...": its own acts, and the acts without a day go
on the days that have no acts of their own yet, with a note saying so.

Two page fetches a night; runs in the nightly Turku loop.

Usage:
  python scraper_turku_ruisrock.py
"""

import re
from datetime import date, timedelta

from bs4 import BeautifulSoup

import turku as t

SITE = "https://ruisrock.fi/en/"
ARTISTS = SITE + "artists/"
TICKETS = SITE + "tickets/"
VENUE = "Ruissalo (Ruisrock)"
MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august",
     "september", "october", "november", "december"], 1)}
DATES = re.compile(r"\b(" + "|".join(MONTHS) + r")\s+(\d{1,2})\s*[–-]\s*(\d{1,2}),?\s*(\d{4})", re.I)
NOTE = ("Some acts have no announced day yet: they are listed on every day "
        "still open until Ruisrock says who plays which day.")


def festival_days(page: str) -> list[date] | None:
    # The page title can still carry last year's dates; the latest ones count.
    found = DATES.findall(" ".join(BeautifulSoup(page, "html.parser").get_text(" ").split()))
    if not found:
        return None
    m = max(found, key=lambda f: (int(f[3]), MONTHS[f[0].lower()], int(f[1])))
    mo, d1, d2, y = MONTHS[m[0].lower()], int(m[1]), int(m[2]), int(m[3])
    first = date(y, mo, d1)
    return [first + timedelta(days=i) for i in range((date(y, mo, d2) - first).days + 1)]


def acts(page: str) -> dict[str, list[str]]:
    """Act name -> its dates (ISO), in the page's order."""
    found: dict[str, list[str]] = {}
    for li in BeautifulSoup(page, "html.parser").select("li.artist[data-dates]"):
        h3 = li.find("h3")
        name = t.clean(h3.get_text(" ")) if h3 else ""
        if name and name not in found:  # the grid and list views repeat every act
            found[name] = re.findall(r"\d{4}-\d{2}-\d{2}", li["data-dates"])
    return found


def main() -> int:
    days = festival_days(t.get(SITE).text)
    if not days:
        print("✗ No festival dates on the Ruisrock front page; the layout probably changed")
        return 1
    year = days[0].year
    if days[-1] < date.today():
        print(f"✓ Ruisrock {year} is over; nothing to add")
        return 0
    lineup = acts(t.get(ARTISTS).text)
    festival = {d.isoformat() for d in days}
    by_day = {d: [a for a, ds in lineup.items() if d in ds] for d in festival}
    no_day = [a for a, ds in lineup.items() if not festival & set(ds)]
    print(f"✓ Ruisrock {year} ({days[0]:%d.%m.}–{days[-1]:%d.%m.}): {len(lineup)} acts, "
          f"{len(no_day)} without a day yet")

    # Acts without a day go to the days with no acts of their own yet (in
    # 2027 Sunday's line-up came out with its day tickets); once every day
    # has some, to every day.
    open_days = [d for d in festival if not by_day[d]] or sorted(festival)
    found = []
    for day in days:
        own = by_day[day.isoformat()]
        names = own + (no_day if day.isoformat() in open_days else [])
        if not names:
            continue
        extra = {"note": NOTE} if len(names) > len(own) else {}
        found.append(t.event(f"Ruisrock {year}: {', '.join(names)}", VENUE, day, None,
                             f"{SITE}#{day.isoformat()}", TICKETS, **extra))
    return t.save("Ruisrock", found, empty_ok=True)


if __name__ == "__main__":
    t.main_guard(main)
