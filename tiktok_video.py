#!/usr/bin/env python3
"""
Weekly TikTok video: "THIS WEEKEND" — the coming Friday–Sunday's gigs in
one city (default the Helsinki region) as a ~20–30 s vertical video
(1080x1920, 30 fps, H.264, no sound).

Posting stays manual: the video has no audio on purpose, so the band's own
song can be picked from TikTok's sound library in the app (using the
recordings ourselves would be a copyright problem, and TikTok's API can't
add library sounds). So the nightly-style job only builds the video and,
with --email, mails it with a ready caption to the owner (MAIL_TO), to save
on the phone and upload in the TikTok app.

Slides are drawn like the Instagram pictures (HTML screenshotted with
headless Chrome/Edge, see instagram_post.py), then joined with ffmpeg
(the one on PATH, else the imageio-ffmpeg package's). Text stays out of
the areas TikTok covers (bottom ~20 %, right edge).

Files: tiktok/<friday>/<city>.mp4 and <city>-caption.txt. The folder is
git-ignored: videos would grow the public repository forever.

Usage:
  python tiktok_video.py                       # the coming weekend, Helsinki
  python tiktok_video.py --city tampere
  python tiktok_video.py --start 2026-12-04    # the weekend of that Friday
  python tiktok_video.py --email               # also mail it to the owner
"""

import argparse
import html
import os
import shutil
import smtplib
import subprocess
import sys
import tempfile
import time
from datetime import date, timedelta
from email.message import EmailMessage
from pathlib import Path

import genres as g
from eventstore import CITIES, load_events
from instagram_post import CITY_TITLES, LOGO, find_browser, gig_name

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "tiktok"
W, H = 1080, 1920
FPS = 30
FADE = 0.4               # seconds of cross-fade between slides
GIGS_PER_SLIDE = 5
MAX_GIG_SLIDES = 7       # about 30 s at most; the rest are left out
DAY_NAMES = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"]
SHORT_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

CSS = """
*{margin:0;box-sizing:border-box} html,body{background:#000;width:1080px;height:1920px;overflow:hidden}
.card{width:1080px;height:1920px;padding:140px 160px 400px 80px;justify-content:center;
 background:radial-gradient(ellipse at 30% 20%,#3b0d55 0%,#12071c 50%,#000 100%);
 color:#e5e7eb;font-family:'Segoe UI','Noto Sans','DejaVu Sans','Liberation Sans',Arial,sans-serif;
 display:flex;flex-direction:column}
.logo{width:170px;height:170px;margin-bottom:40px}
.kicker{font-size:44px;font-weight:700;color:#a855f7;letter-spacing:8px}
.big{font-size:118px;line-height:1.02;font-weight:900;color:#f3e8ff;letter-spacing:2px;margin:18px 0 26px}
.city{font-size:52px;font-weight:800;color:#f472b6;letter-spacing:4px}
.sub{font-size:44px;color:#d1d5db;margin-top:26px}
.day{font-size:74px;font-weight:900;color:#c084fc;letter-spacing:6px}
.date{font-size:40px;color:#9ca3af;margin:4px 0 46px;letter-spacing:2px}
.gig{margin-bottom:40px}
.band{font-size:54px;line-height:1.12;font-weight:800;color:#f9fafb;
 display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.venue{font-size:34px;color:#9ca3af;margin-top:6px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.genres{font-size:30px;color:#a855f7;margin-top:2px}
.more{font-size:38px;color:#f472b6;margin-top:10px}
.site{font-size:84px;font-weight:900;color:#f3e8ff;margin-top:30px}
.ask{font-size:52px;color:#f472b6;margin-top:80px;font-weight:700}
"""


# --- Gigs ------------------------------------------------------------------

def coming_friday(today: date) -> date:
    """This weekend's Friday: today on Fri, yesterday on Sat, ...; else the next one."""
    wd = today.weekday()
    return today - timedelta(days=wd - 4) if wd >= 4 else today + timedelta(days=4 - wd)


def weekend_gigs(city: str, friday: date) -> dict[str, list[dict]]:
    """Default-genre, not cancelled gigs Fri–Sun (from today on), per day."""
    config = g.load_json(g.CONFIG_FILE, {})
    first = max(friday, date.today()).isoformat()
    end = (friday + timedelta(days=3)).isoformat()
    days: dict[str, list[dict]] = {}
    for e in sorted(load_events(None if city == "helsinki" else city),
                    key=lambda e: (e["date"], e["artist"].casefold())):
        if (e.get("status") != "cancelled" and first <= e["date"][:10] < end
                and g.shown_by_default(e.get("genres", []), config)):
            days.setdefault(e["date"][:10], []).append(e)
    return days


def fmt(d: date) -> str:
    return f"{d.day}.{d.month}."


# --- Slides ----------------------------------------------------------------

def page(body: str) -> str:
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{CSS}</style></head>'
            f'<body><div class="card">{body}</div></body></html>')


def title_slide(city: str, friday: date, total: int) -> str:
    sunday = friday + timedelta(days=2)
    return page(f'<img class="logo" src="{LOGO.as_uri()}">'
                f'<div class="kicker">DARK SUOMI</div>'
                f'<div class="big">THIS<br>WEEKEND</div>'
                f'<div class="city">{CITY_TITLES[city]}</div>'
                f'<div class="sub">Fri {fmt(friday)} – Sun {fmt(sunday)} · {total} gig{"s" if total != 1 else ""}</div>')


def day_slide(day: str, gigs: list[dict], more: int) -> str:
    d = date.fromisoformat(day)
    rows = []
    for e in gigs:
        where = e["venue"] + (f", {e['city']}" if e.get("city") not in (None, "", "Helsinki", "Tampere",
                                                                          "Oulu", "Turku") else "")
        genres = " · ".join((e.get("genres") or [])[:3])
        rows.append(f'<div class="gig"><div class="band">{html.escape(gig_name(e))}</div>'
                    f'<div class="venue">{html.escape(where)}</div>'
                    + (f'<div class="genres">{html.escape(genres)}</div>' if genres else "")
                    + '</div>')
    extra = f'<div class="more">+ {more} more on darksuomi.fi</div>' if more else ""
    return page(f'<div class="day">{DAY_NAMES[d.weekday()]}</div>'
                f'<div class="date">{fmt(d)}</div>{"".join(rows)}{extra}')


def end_slide() -> str:
    return page(f'<img class="logo" src="{LOGO.as_uri()}">'
                f'<div class="kicker">ALL GIGS, TICKETS &amp; SETLISTS</div>'
                f'<div class="site">darksuomi.fi</div>'
                f'<div class="ask">Which one are you going to?</div>')


def slides(city: str, friday: date) -> list[tuple[str, float]]:
    """[(html, seconds)]: title, a slide per day (busy days split), the end."""
    days = weekend_gigs(city, friday)
    total = sum(map(len, days.values()))
    out = [(title_slide(city, friday, total), 2.6)]
    gig_slides = []
    for day, gigs in days.items():
        chunks = [gigs[i:i + GIGS_PER_SLIDE] for i in range(0, len(gigs), GIGS_PER_SLIDE)]
        for chunk in chunks:
            gig_slides.append((day, chunk))
    # Too many: keep each day's first slides, as evenly as possible.
    while len(gig_slides) > MAX_GIG_SLIDES:
        per_day: dict[str, int] = {}
        for day, _ in gig_slides:
            per_day[day] = per_day.get(day, 0) + 1
        busiest = max(per_day, key=lambda k: per_day[k])
        last = max(i for i, (day, _) in enumerate(gig_slides) if day == busiest)
        gig_slides.pop(last)
    shown_per_day: dict[str, int] = {}
    for day, chunk in gig_slides:
        shown_per_day[day] = shown_per_day.get(day, 0) + len(chunk)
    last_of_day = {day: i for i, (day, _) in enumerate(gig_slides)}
    for i, (day, chunk) in enumerate(gig_slides):
        more = len(days[day]) - shown_per_day[day] if last_of_day[day] == i else 0
        out.append((day_slide(day, chunk, more), 1.8 + 0.75 * len(chunk)))
    out.append((end_slide(), 3.0))
    return out if gig_slides else []


def screenshot(browser: str, html_file: Path, png: Path, profile: Path) -> None:
    subprocess.run([browser, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                    "--force-device-scale-factor=1", "--no-first-run", "--no-sandbox",
                    f"--user-data-dir={profile}", f"--window-size={W},{H}",
                    f"--screenshot={png}", html_file.as_uri()],
                   check=True, capture_output=True, timeout=120)
    for _ in range(60):  # Edge on Windows may return before writing
        if png.exists() and png.stat().st_size > 0:
            return
        time.sleep(0.5)
    raise SystemExit(f"The browser didn't write {png.name}.")


# --- Video -----------------------------------------------------------------

def ffmpeg_exe() -> str:
    if path := shutil.which("ffmpeg"):
        return path
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        raise SystemExit("No ffmpeg: install it or `pip install imageio-ffmpeg`.")


def make_video(pngs: list[Path], durations: list[float], out: Path) -> None:
    """Still slides joined with cross-fades; each slide also zooms in a touch."""
    args = [ffmpeg_exe(), "-y", "-loglevel", "error"]
    for png, dur in zip(pngs, durations):
        args += ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur + FADE:.2f}", "-i", str(png)]
    parts = []
    for i, dur in enumerate(durations):
        frames = int((dur + FADE) * FPS)
        # Slow push-in from 100 % to ~104 % over the slide.
        parts.append(f"[{i}:v]scale={W * 2}:{H * 2},zoompan=z='1+0.04*on/{frames}':"
                     f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS},"
                     f"format=yuv420p,setsar=1[s{i}]")
    last, offset = "s0", durations[0]
    for i in range(1, len(durations)):
        parts.append(f"[{last}][s{i}]xfade=transition=fade:duration={FADE}:offset={offset:.2f}[x{i}]")
        last, offset = f"x{i}", offset + durations[i]
    args += ["-filter_complex", ";".join(parts), "-map", f"[{last}]",
             "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
             "-r", str(FPS), "-movflags", "+faststart", str(out)]
    subprocess.run(args, check=True)


def caption(city: str, friday: date, days: dict[str, list[dict]]) -> str:
    lines = [f"This weekend in {CITY_TITLES[city].title()} 🦇 Fri {fmt(friday)} – Sun "
             f"{fmt(friday + timedelta(days=2))}", ""]
    for day, gigs in days.items():
        d = date.fromisoformat(day)
        names = ", ".join(gig_name(e).split(",")[0] for e in gigs[:6])
        more = f" +{len(gigs) - 6}" if len(gigs) > 6 else ""
        lines.append(f"{SHORT_DAYS[d.weekday()]}: {names}{more}")
    lines += ["", "All gigs, tickets & setlists: darksuomi.fi", "",
              "#darksuomi #keikat #livemusic #metal #rock #punk #goth #" + city]
    return "\n".join(lines)


def sound_ideas(days: dict[str, list[dict]]) -> str:
    """Headliners to search for in TikTok's sounds (first band of each gig)."""
    names = []
    for gigs in days.values():
        for e in gigs:
            first = (e.get("artists") or [e["artist"]])[0]
            if first not in names:
                names.append(first)
    return ", ".join(names[:8])


def build(city: str, friday: date) -> tuple[Path, str] | None:
    from PIL import Image

    plan = slides(city, friday)
    if not plan:
        print(f"No gigs in {city} for the weekend of {fmt(friday)}: no video.")
        return None
    folder = OUT_DIR / friday.isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    browser = find_browser()
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        pngs = []
        for i, (body, _) in enumerate(plan):
            html_file = tmp_dir / f"{i}.html"
            html_file.write_text(body, encoding="utf-8")
            raw = tmp_dir / f"raw{i}.png"
            screenshot(browser, html_file, raw, tmp_dir / "profile")
            png = tmp_dir / f"{i}.png"
            with Image.open(raw) as im:
                im.convert("RGB").crop((0, 0, W, H)).save(png)
            pngs.append(png)
        video = folder / f"{city}.mp4"
        make_video(pngs, [d for _, d in plan], video)
    days = weekend_gigs(city, friday)
    text = caption(city, friday, days)
    (folder / f"{city}-caption.txt").write_text(text + "\n", encoding="utf-8")
    seconds = sum(d for _, d in plan)
    print(f"✓ {video.relative_to(ROOT)}: {len(plan)} slides, {seconds:.0f} s, "
          f"{video.stat().st_size / 1e6:.1f} MB")
    return video, text + f"\n\n---\nSound ideas (search in TikTok's sounds): {sound_ideas(days)}"


def email(videos: list[tuple[Path, str]], friday: date) -> None:
    env = lambda k: os.environ.get(k, "").strip()
    user, password, to = env("SMTP_USERNAME"), env("SMTP_PASSWORD"), env("MAIL_TO")
    if not (user and password and to):
        print("SMTP_USERNAME / SMTP_PASSWORD / MAIL_TO not set; no email.")
        return
    msg = EmailMessage()
    msg["Subject"] = f"Dark Suomi TikTok video: weekend {fmt(friday)}–{fmt(friday + timedelta(days=2))}"
    msg["From"] = f"Dark Suomi <{user}>"
    msg["To"] = to
    body = ["Save the video on your phone, upload it in the TikTok app, add a sound "
            "and paste the caption.", ""]
    for video, text in videos:
        body += [f"== {video.name} ==", "", text, ""]
    msg.set_content("\n".join(body))
    for video, _ in videos:
        msg.add_attachment(video.read_bytes(), maintype="video", subtype="mp4",
                           filename=f"darksuomi-{friday.isoformat()}-{video.name}")
    with smtplib.SMTP_SSL(env("SMTP_HOST") or "smtp.gmail.com", 465, timeout=120) as smtp:
        smtp.login(user, password)
        smtp.send_message(msg)
    print(f"✓ Emailed {len(videos)} video(s) to the owner")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--city", default="helsinki", choices=["helsinki", *CITIES, "all"])
    parser.add_argument("--start", help="the weekend's Friday, YYYY-MM-DD (default: the coming one)")
    parser.add_argument("--email", action="store_true", help="mail the video(s) to the owner")
    args = parser.parse_args()

    friday = date.fromisoformat(args.start) if args.start else coming_friday(date.today())
    cities = ["helsinki", *CITIES] if args.city == "all" else [args.city]
    made = [v for c in cities if (v := build(c, friday))]
    if args.email and made:
        email(made, friday)
    return 0


if __name__ == "__main__":
    sys.exit(main())
