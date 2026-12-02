#!/usr/bin/env python3
"""
Weekly Instagram post for @darksuomievents: "GIGS THIS WEEK", the next
7 days' gigs (bands · venue, grouped by day) in Helsinki, Tampere, Oulu and Turku,
as one post of 1–10 pictures (1080x1350) plus a caption.

The gigs are the site's default genres, cancelled ones left out. Cities
share a picture while they fit; a busy city continues on the next picture.

Pictures are drawn as HTML and screenshotted with headless Chrome or Edge,
then saved as JPEG (Instagram takes only JPEG) to instagram/<start date>/
together with caption.txt. Instagram's API fetches pictures from a public
URL, so --post uses the copies on GitHub (raw.githubusercontent.com): the
workflow commits and pushes the folder before posting.

Needs INSTAGRAM_ACCESS_TOKEN for --check and --post: the token from the
Meta app "DarkSuomi Poster" (Instagram API with Unified Login). The
Instagram account is looked up with it, so no account ID is needed.

Usage:
  python instagram_post.py                    # build this week's pictures (draft)
  python instagram_post.py --start 2026-11-30 # another week
  python instagram_post.py --check            # does the token work?
  python instagram_post.py --post             # build, then publish (pushed first!)
  python instagram_post.py --post --no-build  # publish the already built folder
  python instagram_post.py --post --folder festivals-2027  # a ready-made one-off post
"""

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

import genres as g
from eventstore import CITIES, load_events

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "instagram"
# Weeks already posted ({"2026-11-30": "https://www.instagram.com/p/…"}), so
# the backup schedule and repeated runs never post a week twice.
POSTED_FILE = OUT_DIR / "posted.json"
LOGO = ROOT / "frontend" / "public" / "logo.webp"
RAW_BASE = "https://raw.githubusercontent.com/jannealatalo/darksuomi/main/instagram"
GRAPH = "https://graph.facebook.com/v27.0"
USERNAME = "darksuomievents"
KEEP_WEEKS = 8  # older folders under instagram/ are removed

# The venues' own Instagram accounts (checked November 2026), @mentioned
# in the caption. Venues without a known account are left out.
VENUE_INSTAGRAM = {
    "Tavastia Klubi": "tavastiaklubi", "Semifinal": "semifinalhelsinki",
    "Kulttuuritalo": "kultsahelsinki", "KULT": "kult_helsinki", "Korjaamo": "korjaamo",
    "On the Rocks": "ontherockshelsinki", "Lepakkomies": "lepishelsinki",
    "Bar Loose": "barloose", "Veikkaus Arena": "veikkausarena",
    "G Livelab": "glivelabhelsinki", "Tiivistämö": "tiivistamo",
    "Suvilahti (Tuska)": "tuskafestival",
    "Suvilahti (Flow Festival)": "flowfestivalhelsinki",
    "Suvilahti (Jytäkesä Go-Go)": "jytakesagogo",
    "Kaivopuisto (Kaivopuisto Blues)": "kaivopuistoblues",
    "Teurastamo (Teurastamo Festivaali)": "teurastamofestivaali", "Tulisuudelma": "tulisuudelma",
    "Nordis (Hellsinki Metal Festival)": "hellsinkimetalfestival", "Ääniwalli": "aaniwalli",
    "Helsingin Jäähalli": "helsinginjaahalli", "Olympiastadion": "olympiastadionhelsinki",
    "Dubrovnik": "dubrovnikclub", "Apollo Live Club": "apolloliveclub", "Allas Live": "allaslive",
    "Espoon kulttuurikeskus": "espoonkulttuurikeskus", "Sellosali": "sellosali",
    "Krapin Paja": "krapinpaja",
    "G Livelab Tampere": "glivelabtampere", "Hiedanranta (Ankea Festival)": "ankeafestival", "Pakkahuone": "tullikamaritre",
    "Tullikamarin Klubi": "tullikamaritre", "Tavara-asema": "tavaraasematre",
    "Vastavirta-klubi": "vastavirta_klubi", "Olympia": "olympiakortteli",
    "Bar Kotelo": "barkotelo", "Nokia Arena": "nokiaarena", "Varjobaari": "varjobaari",
    "Tarkastamo": "tarkastamo_oulu", "Tullisali": "tullisali",
    "Oulun Musiikkikeskus": "oulunmusiikkikeskus", "Toppila Klubi": "toppilaklubi",
    "Tukikohta": "tukikohta_oulu", "Hevimesta": "hevimestaoulu", "Kantakrouvi": "kantakrouvi",
    "Logomo": "logomoturku", "Musiikkitalo Fuuga": "musiikkitalofuuga",
    "Fuusio": "fuusioturku", "Apollo Turku": "apolloturku", "Taiteen talo": "taiteentalo",
}
BAND_FILES = {
    "helsinki": ROOT / "frontend" / "data" / "bands.json",
    "tampere": ROOT / "frontend" / "data" / "tampere" / "bands.json",
    "oulu": ROOT / "frontend" / "data" / "oulu" / "bands.json",
    "turku": ROOT / "frontend" / "data" / "turku" / "bands.json",
}
MAX_TAGS = 20  # Instagram's limit of people tagged in one picture
MAX_POST_TAGS = 30  # more in one post and Instagram refuses it (see picture_tags)
TAG_X, TAG_STEP = 0.15, 0.2  # tags along the gig's line (shares of the width)
MAX_VENUE_MENTIONS = 15  # in the caption, the venues with most gigs first

# Helsinki's list covers Espoo and Vantaa too.
CITY_TITLES = {"helsinki": "HELSINKI-ESPOO-VANTAA", "tampere": "TAMPERE", "oulu": "OULU", "turku": "TURKU"}
DAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]

# Picture layout in pixels (must match CSS below). The list area is what's
# left of 1350 after padding, the header and the footer.
WIDTH, HEIGHT = 1080, 1350
LIST_HEIGHT = 1350 - 2 * 48 - 150 - 60
CITY_H, DAY_H, GIG_H = 62, 44, 30
MAX_PICTURES = 10  # Instagram's carousel limit

CSS = """
*{margin:0;box-sizing:border-box} html,body{background:#000;width:1080px;height:1350px;overflow:hidden}
.card{width:1080px;height:1350px;padding:48px 64px;
 background:radial-gradient(ellipse at top,#2a0a3d 0%,#0b0610 55%,#000 100%);
 color:#e5e7eb;font-family:'Segoe UI','Noto Sans','DejaVu Sans','Liberation Sans',Arial,sans-serif;
 display:flex;flex-direction:column;overflow:hidden}
.head{display:flex;align-items:center;gap:28px;height:150px;padding-bottom:22px}
.head img{width:128px;height:128px}
.t1{font-size:56px;font-weight:800;color:#c084fc;letter-spacing:2px;white-space:nowrap}
.t2{font-size:30px;color:#9ca3af;margin-top:4px;white-space:nowrap}
.list{height:LIST_HEIGHTpx;overflow:hidden}
.city{height:62px;padding-top:16px;font-size:38px;line-height:46px;font-weight:800;color:#f472b6;letter-spacing:3px}
.day{height:44px;padding-top:12px;font-size:24px;line-height:32px;font-weight:700;color:#a855f7;letter-spacing:2px}
.gig{font-size:24px;line-height:30px;overflow-wrap:anywhere}
.v{white-space:nowrap}
.b{color:#f3f4f6;font-weight:600}.v{color:#9ca3af}
.foot{margin-top:auto;height:60px;padding-top:24px;font-size:26px;color:#a855f7;text-align:center;letter-spacing:1px}
""".replace("LIST_HEIGHT", str(LIST_HEIGHT))


# --- Gigs ------------------------------------------------------------------

def week_gigs(start: date) -> dict[str, list[dict]]:
    """The default-genre gigs of start..start+6 per city, in date order."""
    config = g.load_json(g.CONFIG_FILE, {})
    end = start + timedelta(days=7)
    out = {}
    for city in ("helsinki", *CITIES):
        gigs = [e for e in load_events(city)
                if e.get("status") != "cancelled"
                and start.isoformat() <= e["date"][:10] < end.isoformat()
                and g.shown_by_default(e.get("genres", []), config)]
        gigs.sort(key=lambda e: (e["date"], e["artist"].casefold()))
        for e in gigs:
            e["_site"] = city
        if gigs:
            out[city] = gigs
    return out


def band_handles() -> dict[tuple[str, int], list[tuple[str, str]]]:
    """(site, event id) -> [(band name, Instagram handle)] for the gig's
    bands, from the band directory's links."""
    out: dict[tuple[str, int], list[tuple[str, str]]] = {}
    for site, path in BAND_FILES.items():
        for key, band in g.load_json(path, {}).items():
            url = (band.get("links") or {}).get("instagram") or ""
            m = re.search(r"instagram\.com/([A-Za-z0-9_.]+)", url)
            if not m or m.group(1).lower() in ("p", "explore", "reel", "accounts"):
                continue
            name = band.get("display") or key
            for event_id in band.get("eventIds", []):
                handles = out.setdefault((site, event_id), [])
                if m.group(1).lower() not in (h for _, h in handles):
                    handles.append((name, m.group(1).lower()))
    return out


def picture_tags(pages: list[list[tuple]]) -> tuple[list[dict], list[dict]]:
    """The bands to tag, placed on their gig's line, and the ones left out:
    ([{"image": 1, "username": ..., "x": ..., "y": ..., "gig": ...}], [...]).

    Instagram refuses a whole post (a bare "unknown error") with too many
    tags: 30 went through, 39 didn't (tag test, 30.11.2026). So at most
    MAX_POST_TAGS per post and MAX_TAGS per picture, each account once,
    headliners first, then each gig's second band, and so on. The ones left
    out go to mentions.txt, for a comment by hand."""
    handles = band_handles()
    candidates = []  # (place in the line-up, image, y, gig, username)
    for image, rows in enumerate(pages, 1):
        y = 48 + 150  # top of the list (padding + header)
        for kind, value in rows:
            height = {"city": CITY_H, "day": DAY_H}.get(kind) or gig_height(value)
            if kind == "gig":
                lineup = [a.casefold() for a in value.get("artists") or []]
                found = handles.get((value["_site"], value["id"]), [])
                ranked = sorted(found, key=lambda nh: lineup.index(nh[0].casefold())
                                if nh[0].casefold() in lineup else 99)
                for rank, (_, h) in enumerate(ranked):
                    candidates.append((rank, image, y, gig_name(value), h))
            y += height
    candidates.sort(key=lambda c: (c[0], c[1], c[2]))
    chosen, left, seen, per_image = [], [], set(), {}
    for rank, image, y, gig, h in candidates:
        if h in seen:
            continue
        seen.add(h)
        if len(chosen) < MAX_POST_TAGS and per_image.get(image, 0) < MAX_TAGS:
            per_image[image] = per_image.get(image, 0) + 1
            chosen.append((image, y, gig, h))
        else:
            left.append({"username": h, "gig": gig})
    tags, on_line = [], {}
    for image, y, gig, h in sorted(chosen, key=lambda c: (c[0], c[1])):
        n = on_line[(image, y)] = on_line.get((image, y), -1) + 1
        tags.append({"image": image, "username": h,
                     "x": round(min(TAG_X + TAG_STEP * n, 0.9), 2),
                     "y": round((y + GIG_H / 2) / HEIGHT, 4), "gig": gig})
    return tags, left


LIST_WIDTH = WIDTH - 2 * 64
_FONTS: dict = {}


def _font(bold: bool):
    """The font the browser most likely draws with (same order as the CSS),
    for measuring text; None if none is found."""
    if bold not in _FONTS:
        from PIL import ImageFont
        names = (["seguisb.ttf", "NotoSans-SemiBold.ttf", "DejaVuSans-Bold.ttf"] if bold
                 else ["segoeui.ttf", "NotoSans-Regular.ttf", "DejaVuSans.ttf"])
        dirs = [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
                Path("/usr/share/fonts"), Path("/usr/local/share/fonts")]
        _FONTS[bold] = None
        for name in names:
            found = next((f for d in dirs if d.exists() for f in d.rglob(name)), None)
            if found:
                _FONTS[bold] = ImageFont.truetype(str(found), 24)
                break
    return _FONTS[bold]


def gig_height(e: dict) -> int:
    """Pixels a gig line takes: long lines wrap instead of being cut, so
    measure the words (bands bold, the venue kept on one line) and wrap them
    like the browser does, with a little room to spare."""
    bold, regular = _font(True), _font(False)
    width = LIST_WIDTH * 0.94
    def w(text: str, b: bool) -> float:
        font = bold if b else regular
        return font.getlength(text) if font else len(text) * (14.5 if b else 13)
    units = [(word, True) for word in gig_name(e).split()]
    units.append((f"· {e['venue']}", False))
    lines, x = 1, 0.0
    for word, b in units:
        size = w(word, b)
        space = w(" ", b) if x else 0
        if x and x + space + size > width:
            lines += 1
            x = 0.0
            space = 0
        # A single word wider than a line breaks inside it (overflow-wrap).
        while size > width:
            lines += 1
            size -= width
        x += space + size
    return GIG_H * lines


def gig_name(e: dict) -> str:
    return ", ".join(e["artists"]) if e.get("artists") else e["artist"]


def date_range(start: date) -> str:
    end = start + timedelta(days=6)
    if start.month == end.month:
        return f"{start.day}.–{end.day}.{end.month}."
    return f"{start.day}.{start.month}.–{end.day}.{end.month}."


# --- Pictures --------------------------------------------------------------

def paginate(by_city: dict[str, list[dict]]) -> list[list[tuple]]:
    """Splits the week into pictures. Each picture is a list of rows:
    ("city", name) / ("day", date) / ("gig", event). A city shares the
    current picture only if it fits there whole; otherwise it starts a new
    one, and a city longer than a picture continues on the next one, split
    between days (a day only if it alone is longer than a picture)."""
    pages: list[list[tuple]] = [[]]
    used = 0

    def new_page():
        nonlocal used
        pages.append([])
        used = 0

    for city, gigs in by_city.items():
        days: dict[str, list[dict]] = {}
        for e in gigs:
            days.setdefault(e["date"][:10], []).append(e)
        city_h = CITY_H + sum(DAY_H + sum(map(gig_height, v)) for v in days.values())
        if used > 0 and used + city_h > LIST_HEIGHT:
            new_page()
        city_on_page = False
        for day, events in days.items():
            need = (0 if city_on_page else CITY_H) + DAY_H + sum(map(gig_height, events))
            if used + need > LIST_HEIGHT and used > 0:
                new_page()
                city_on_page = False
                need = CITY_H + DAY_H + sum(map(gig_height, events))
            if not city_on_page:
                pages[-1].append(("city", city))
                used += CITY_H
                city_on_page = True
            pages[-1].append(("day", day))
            used += DAY_H
            for e in events:
                if used + gig_height(e) > LIST_HEIGHT:  # one huge day: continue on a new picture
                    new_page()
                    pages[-1] += [("city", city), ("day", day)]
                    used = CITY_H + DAY_H
                pages[-1].append(("gig", e))
                used += gig_height(e)
    return [p for p in pages if p]


def page_html(rows: list[tuple], start: date) -> str:
    cities = []
    for kind, value in rows:
        if kind == "city" and CITY_TITLES[value] not in cities:
            cities.append(CITY_TITLES[value])
    body = []
    for kind, value in rows:
        if kind == "city":
            body.append(f'<div class="city">{CITY_TITLES[value]}</div>')
        elif kind == "day":
            d = date.fromisoformat(value)
            body.append(f'<div class="day">{DAYS[d.weekday()]} {d.day}.{d.month}.</div>')
        else:
            body.append(f'<div class="gig"><span class="b">{html.escape(gig_name(value))}</span>'
                        f' <span class="v">· {html.escape(value["venue"])}</span></div>')
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body>'
            f'<div class="card"><div class="head"><img src="{LOGO.as_uri()}"><div>'
            f'<div class="t1">GIGS THIS WEEK</div>'
            f'<div class="t2">{" &amp; ".join(cities)} · {date_range(start)}</div></div></div>'
            f'<div class="list">{"".join(body)}</div>'
            f'<div class="foot">All gigs &amp; tickets: darksuomi.fi</div></div></body></html>')


def find_browser() -> str:
    for name in ("google-chrome", "chromium", "chromium-browser", "chrome", "msedge"):
        if path := shutil.which(name):
            return path
    for path in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                 r"C:\Program Files\Google\Chrome\Application\chrome.exe"):
        if Path(path).exists():
            return path
    raise SystemExit("No Chrome, Chromium or Edge found for drawing the pictures.")


def screenshot(browser: str, html_file: Path, png: Path, profile: Path) -> None:
    subprocess.run([browser, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                    "--force-device-scale-factor=1", "--no-first-run", "--no-sandbox",
                    f"--user-data-dir={profile}", f"--window-size={WIDTH},{HEIGHT}",
                    f"--screenshot={png}", html_file.as_uri()],
                   check=True, capture_output=True, timeout=120)
    # Edge on Windows may hand the work to another process and return early.
    for _ in range(60):
        if png.exists() and png.stat().st_size > 0:
            time.sleep(0.5)  # let it finish writing
            return
        time.sleep(0.5)
    raise SystemExit(f"The browser didn't write {png.name}.")


def caption(by_city: dict[str, list[dict]], start: date) -> str:
    counts = " · ".join(f"{CITY_TITLES[c].title()} {len(gs)}" for c, gs in by_city.items())
    gig_counts: dict[str, int] = {}
    for gigs in by_city.values():
        for e in gigs:
            if h := VENUE_INSTAGRAM.get(e["venue"]):
                gig_counts[h] = gig_counts.get(h, 0) + 1
    venues = [f"@{h}" for h in sorted(gig_counts, key=lambda h: -gig_counts[h])]
    venues = venues[:MAX_VENUE_MENTIONS]
    tags = ["#darksuomi", "#keikat", "#livemusic", "#metal", "#punk", "#goth", "#rock"]
    tags += ["#" + c for c in by_city]
    return (f"🦇 GIGS THIS WEEK · {date_range(start)}\n\n"
            f"{counts} gigs — swipe through the week 👉\n\n"
            "Full list, tickets and setlists: darksuomi.fi (link in bio)\n"
            "Something missing? Tell us in the comments.\n\n"
            + (f"📍 {' '.join(venues)}\n\n" if venues else "")
            + " ".join(tags))


def build(start: date) -> Path | None:
    from PIL import Image

    by_city = week_gigs(start)
    if not by_city:
        print(f"No gigs for {date_range(start)}: nothing to post.")
        return None
    pages = paginate(by_city)
    if len(pages) > MAX_PICTURES:
        print(f"{len(pages)} pictures is over Instagram's {MAX_PICTURES}; the rest are left out.")
        pages = pages[:MAX_PICTURES]

    folder = OUT_DIR / start.isoformat()
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    browser = find_browser()
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for i, rows in enumerate(pages, 1):
            html_file = tmp_dir / f"{i}.html"
            html_file.write_text(page_html(rows, start), encoding="utf-8")
            png = tmp_dir / f"{i}.png"
            screenshot(browser, html_file, png, tmp_dir / "profile")
            with Image.open(png) as im:
                im.convert("RGB").crop((0, 0, WIDTH, HEIGHT)).save(
                    folder / f"{i}.jpg", "JPEG", quality=90, optimize=True)
    (folder / "caption.txt").write_text(caption(by_city, start) + "\n", encoding="utf-8")
    tags, left = picture_tags(pages)
    (folder / "tags.json").write_text(json.dumps(tags, indent=1, ensure_ascii=False) + "\n",
                                      encoding="utf-8")
    # The bands that didn't fit in the tags, to paste into a comment by hand.
    mentions = folder / "mentions.txt"
    if left:
        mentions.write_text(" ".join("@" + t["username"] for t in left) + "\n", encoding="utf-8")
    elif mentions.exists():
        mentions.unlink()

    # Keep the last weeks only.
    for old in OUT_DIR.iterdir():
        try:
            if old.is_dir() and date.fromisoformat(old.name) < start - timedelta(weeks=KEEP_WEEKS):
                shutil.rmtree(old)
        except ValueError:
            pass

    total = sum(len(v) for v in by_city.values())
    print(f"{total} gigs on {len(pages)} picture(s) in {folder.relative_to(ROOT)}, "
          f"{len(tags)} band tag(s)")
    return folder


# --- Instagram API ---------------------------------------------------------

class ApiError(Exception):
    pass


def api(method: str, path: str, **params) -> dict:
    params["access_token"] = os.environ["INSTAGRAM_ACCESS_TOKEN"]
    r = requests.request(method, f"{GRAPH}/{path}", params=params, timeout=60)
    data = r.json() if r.content else {}
    if not r.ok or "error" in data:
        err = data.get("error", {})
        raise ApiError(f"Instagram API {method} /{path}: HTTP {r.status_code} "
                       f"{err.get('message', r.text[:300])} (code {err.get('code')})")
    return data


def account_id() -> str:
    data = api("GET", "me/assigned_instagram_accounts", fields="id,username").get("data", [])
    for a in data:
        if a.get("username", "").lower() == USERNAME:
            return a["id"]
    if len(data) == 1:
        return data[0]["id"]
    raise SystemExit(f"The token gives no access to @{USERNAME} (accounts: "
                     f"{[a.get('username') for a in data]}).")


def wait_ready(container: str) -> None:
    for _ in range(30):
        status = api("GET", container, fields="status_code").get("status_code")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            raise SystemExit(f"Instagram couldn't process media {container}: {status}")
        time.sleep(5)
    raise SystemExit(f"Instagram media {container} still not ready.")


def item(ig: str, url: str, tags: list[dict], **params) -> str:
    """A media container for one picture with as many of its tags as
    Instagram takes. One bad account (deleted, renamed, wrong link) makes
    Instagram refuse all of a picture's tags, so then each tag is tried on
    its own and only the accepted ones are kept. The token can't look
    accounts up in advance (no business discovery with Unified Login)."""
    name = url.rsplit("/", 1)[-1]

    def create(with_tags: list[dict]) -> str:
        extra = {}
        if with_tags:
            extra["user_tags"] = json.dumps(
                [{k: t[k] for k in ("username", "x", "y")} for t in with_tags])
        return api("POST", f"{ig}/media", image_url=url, **extra, **params)["id"]

    if not tags:
        return create([])
    try:
        container = create(tags)
        print(f"  {name}: tagged {', '.join('@' + t['username'] for t in tags)}")
        return container
    except ApiError as e:
        print(f"  {name}: Instagram refused the tags together ({e}); trying them one by one")
    good = []
    for t in tags:
        try:
            create([t])  # a test container; never published, Instagram drops it in a day
            good.append(t)
        except ApiError:
            print(f"  {name}: can't tag @{t['username']}")
    if good:
        try:
            container = create(good)
            print(f"  {name}: tagged {', '.join('@' + t['username'] for t in good)}")
            return container
        except ApiError as e:
            print(f"  {name}: tags refused again ({e}); posting it untagged")
    return create([])


def publish(folder: Path) -> None:
    posted = json.loads(POSTED_FILE.read_text(encoding="utf-8")) if POSTED_FILE.exists() else {}
    if folder.name in posted:
        raise SystemExit(f"The week of {folder.name} is already posted: {posted[folder.name]} "
                         f"(remove it from {POSTED_FILE.name} to post again).")
    ig = account_id()
    pictures = sorted(folder.glob("*.jpg"), key=lambda p: int(p.stem))
    text = (folder / "caption.txt").read_text(encoding="utf-8").strip()
    urls = [f"{RAW_BASE}/{folder.name}/{p.name}" for p in pictures]
    for url in urls:  # pushed and reachable?
        if requests.head(url, timeout=30).status_code != 200:
            raise SystemExit(f"{url} isn't reachable: push the folder first.")

    tags_file = folder / "tags.json"
    tags = json.loads(tags_file.read_text(encoding="utf-8")) if tags_file.exists() else []
    print(f"Trying {len(tags)} band tag(s).")

    def tags_of(n: int) -> list[dict]:
        return [t for t in tags if t["image"] == n]

    # Instagram sometimes refuses the post with a bare "unknown error" (HTTP
    # 500). Try again without the venue @mentions, then without band tags,
    # so the week's gigs go out anyway; the log says what was left out.
    plain = "\n".join(line for line in text.splitlines()
                      if not line.startswith("📍")).replace("\n\n\n", "\n\n")
    attempts = [("as drawn", text, True), ("without the venue mentions", plain, True),
                ("without band tags or venue mentions", plain, False)]
    container = None
    for i, (label, caption_text, with_tags) in enumerate(attempts):
        try:
            if len(urls) == 1:
                container = item(ig, urls[0], tags_of(1) if with_tags else [],
                                 caption=caption_text)
            else:
                children = [item(ig, u, tags_of(n) if with_tags else [],
                                 is_carousel_item="true")
                            for n, u in enumerate(urls, 1)]
                for c in children:
                    wait_ready(c)
                container = api("POST", f"{ig}/media", media_type="CAROUSEL",
                                children=",".join(children), caption=caption_text)["id"]
            if i:
                print(f"Instagram took the post {label}.")
            break
        except ApiError as e:
            print(f"Instagram refused the post {label}: {e}")
    if container is None:
        raise SystemExit("Instagram refused every version of the post.")
    wait_ready(container)
    media = api("POST", f"{ig}/media_publish", creation_id=container)["id"]
    link = api("GET", media, fields="permalink").get("permalink", media)
    print(f"Posted {len(urls)} picture(s): {link}")
    posted[folder.name] = link
    POSTED_FILE.write_text(json.dumps(posted, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def tag_test(folder: Path) -> None:
    """Find out how many band tags Instagram takes in one carousel: builds
    carousel containers with the first N accepted tags (spread over the
    pictures as drawn) for several N and reports which ones Instagram
    accepts. Nothing is published; unused containers expire in a day."""
    ig = account_id()
    pictures = sorted(folder.glob("*.jpg"), key=lambda p: int(p.stem))
    urls = [f"{RAW_BASE}/{folder.name}/{p.name}" for p in pictures]
    tags = json.loads((folder / "tags.json").read_text(encoding="utf-8"))
    # Leave out accounts Instagram can't tag at all, so they don't muddle the test.
    good = []
    for t in tags:
        try:
            api("POST", f"{ig}/media", image_url=urls[t["image"] - 1], is_carousel_item="true",
                user_tags=json.dumps([{k: t[k] for k in ("username", "x", "y")}]))
            good.append(t)
        except ApiError:
            print(f"  can't tag @{t['username']} at all")
    print(f"{len(good)} taggable band tags over {len(urls)} pictures")
    once, seen = [], set()
    for t in good:
        if t["username"] not in seen:
            seen.add(t["username"])
            once.append(t)
    plans = [(f"{n:>2} tags", good[:n]) for n in sorted({20, 25, 30, 31, 32, 33, 34, 35, 36, 37, 38, len(good)})
             if n <= len(good)]
    plans.append((f"{len(once):>2} tags, each account once", once))
    for label, use in plans:
        per = {i: [t for t in use if t["image"] == i] for i in range(1, len(urls) + 1)}
        try:
            children = []
            for i, u in enumerate(urls, 1):
                extra = {"user_tags": json.dumps([{k: t[k] for k in ("username", "x", "y")}
                                                  for t in per[i]])} if per[i] else {}
                children.append(api("POST", f"{ig}/media", image_url=u,
                                    is_carousel_item="true", **extra)["id"])
            for c in children:
                wait_ready(c)
            api("POST", f"{ig}/media", media_type="CAROUSEL", children=",".join(children),
                caption="tag test, not published")
            result = "accepted"
        except (ApiError, SystemExit) as e:
            result = f"REFUSED ({e})"
        counts = "+".join(str(len(per[i])) for i in per)
        print(f"  {label} ({counts} per picture): {result}")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--start", type=date.fromisoformat, help="first day (default: today)")
    p.add_argument("--check", action="store_true", help="only check the token and account")
    p.add_argument("--post", action="store_true", help="publish to Instagram")
    p.add_argument("--no-build", action="store_true", help="publish the folder built earlier")
    p.add_argument("--folder", help="a ready-made post in instagram/<FOLDER>/ (1.jpg, 2.jpg... "
                   "and caption.txt), e.g. a one-off festival post; nothing is built")
    p.add_argument("--tag-test", action="store_true",
                   help="find how many band tags a carousel takes; publishes nothing")
    args = p.parse_args()

    if (args.check or args.post or args.tag_test) and not os.environ.get("INSTAGRAM_ACCESS_TOKEN"):
        print("INSTAGRAM_ACCESS_TOKEN is not set.", file=sys.stderr)
        return 1
    if args.check:
        try:
            ig = account_id()
            info = api("GET", ig, fields="username,media_count")
            print(f"Token works: @{info.get('username')} ({info.get('media_count')} posts), id {ig}")
            pages = paginate(week_gigs(args.start or datetime.now().date()))
            handles = {t["username"] for t in picture_tags(pages)[0]}
            print(f"{len(handles)} band accounts this week would be tagged; Instagram "
                  "checks them only when posting (bad ones are left out then).")
        except ApiError as e:
            print(e, file=sys.stderr)
            return 1
        return 0

    start = args.start or datetime.now().date()
    folder = OUT_DIR / (args.folder or start.isoformat())
    if not args.no_build and not args.folder:
        folder = build(start)
        if folder is None:
            return 0
    if args.tag_test:
        try:
            tag_test(folder)
        except ApiError as e:
            print(e, file=sys.stderr)
            return 1
        return 0
    if args.post:
        if not (folder / "caption.txt").exists():
            print(f"Nothing built in {folder}.", file=sys.stderr)
            return 1
        try:
            publish(folder)
        except ApiError as e:
            print(e, file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
