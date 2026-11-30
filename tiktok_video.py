#!/usr/bin/env python3
"""
Weekly TikTok video: "THIS WEEKEND" — the coming Friday–Sunday's gigs in
one city (default the Helsinki region) as a ~30 s vertical video
(1080x1920, 30 fps, H.264, no sound), cut fast the way TikTok is watched:

  * an intro of three quick punch cards: THIS / WEEKEND / city + dates;
  * a flash card per day (FRIDAY 4.12.), each day in its own colour;
  * one card per gig, ~1.25 s: the band name slides in big, the venue and
    genres below it, a "3/21" counter on top, the card slowly zooming in;
    cards change with a quick slide;
  * an outro with darksuomi.fi.

Posting stays manual: the video has no audio on purpose, so the band's own
song can be picked from TikTok's sound library in the app (using the
recordings ourselves would be a copyright problem, and TikTok's API can't
add library sounds). With --email the video and a ready caption are mailed
to the owner (MAIL_TO), to save on the phone and upload in the TikTok app.

Cards are drawn like the Instagram pictures (HTML screenshotted with
headless Chrome/Edge, see instagram_post.py); a gig card is two pictures,
the card and the band name on a transparent layer, which ffmpeg (the one
on PATH, else the imageio-ffmpeg package's) moves and joins. Text stays
out of the areas TikTok covers (bottom ~20 %, right edge).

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
MAX_GIGS = 22            # about 35 s at most; the rest are counted in the outro
GIG_SECONDS = 1.25
DAY_NAMES = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"]
SHORT_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
# Per weekday (Fri, Sat, Sun): background glow and accent colour.
DAY_COLOURS = {4: ("#3b0d55", "#c084fc"), 5: ("#4a0a35", "#f472b6"), 6: ("#0d2a55", "#60a5fa")}

BASE_CSS = """
*{margin:0;box-sizing:border-box}
html,body{width:1080px;height:1920px;overflow:hidden;background:transparent}
body{font-family:'Segoe UI','Noto Sans','DejaVu Sans','Liberation Sans',Arial,sans-serif;color:#e5e7eb}
.bg{position:absolute;inset:0;background:radial-gradient(ellipse at 30% 25%,GLOW 0%,#0b0610 55%,#000 100%)}
.abs{position:absolute;left:80px;right:150px}
"""


def page(body: str, glow: str = "#3b0d55", transparent: bool = False) -> str:
    bg = "" if transparent else '<div class="bg"></div>'
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>'
            f'{BASE_CSS.replace("GLOW", glow)}</style></head><body>{bg}{body}</body></html>')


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


def pick_gigs(days: dict[str, list[dict]]) -> dict[str, list[dict]]:
    """At most MAX_GIGS, taken day by day in turn so every day gets its share."""
    queues = {d: list(v) for d, v in days.items()}
    chosen: dict[str, list[dict]] = {d: [] for d in days}
    left = MAX_GIGS
    while left and any(queues.values()):
        for d in days:
            if queues[d] and left:
                chosen[d].append(queues[d].pop(0))
                left -= 1
    return {d: v for d, v in chosen.items() if v}


def fmt(d: date) -> str:
    return f"{d.day}.{d.month}."


# --- Cards -----------------------------------------------------------------
# A card: {"base": html, "layer": html or None, "dur": s, "into": transition,
#          "zoom": how much it zooms in over its time}

def punch(word: str, colour: str) -> dict:
    size = min(230, 1150 // len(word))  # "WEEKEND" must fit the width too
    return {"base": page(f'<div class="abs" style="top:620px;font-size:{size}px;font-weight:900;'
                         f'line-height:1;color:{colour};letter-spacing:4px">{word}</div>'),
            "dur": 0.5, "into": "cut", "zoom": 0.10}


def city_card(city: str, friday: date, total: int) -> dict:
    sunday = friday + timedelta(days=2)
    body = (f'<div class="abs" style="top:520px">'
            f'<img src="{LOGO.as_uri()}" style="width:190px;height:190px;margin-bottom:40px">'
            f'<div style="font-size:96px;font-weight:900;line-height:1.05;color:#f472b6;letter-spacing:3px">'
            f'{html.escape(CITY_TITLES[city]).replace("-", "-<br>")}</div>'
            f'<div style="font-size:52px;color:#e5e7eb;margin-top:34px">Fri {fmt(friday)} – Sun {fmt(sunday)}</div>'
            f'<div style="font-size:52px;color:#a855f7;margin-top:8px;font-weight:700">{total} gigs</div></div>')
    return {"base": page(body), "dur": 1.5, "into": "cut", "zoom": 0.06}


def day_card(day: str) -> dict:
    d = date.fromisoformat(day)
    glow, accent = DAY_COLOURS.get(d.weekday(), DAY_COLOURS[4])
    body = (f'<div class="abs" style="top:700px">'
            f'<div style="font-size:150px;font-weight:900;color:{accent};letter-spacing:6px;line-height:1">'
            f'{DAY_NAMES[d.weekday()]}</div>'
            f'<div style="font-size:70px;color:#e5e7eb;margin-top:20px;letter-spacing:4px">{fmt(d)}</div></div>')
    return {"base": page(body, glow), "dur": 0.75, "into": "fadewhite", "zoom": 0.12}


def band_size(name: str) -> int:
    n = len(name)
    return 128 if n <= 12 else 108 if n <= 18 else 88 if n <= 28 else 70 if n <= 45 else 58


def gig_card(e: dict, day: str, number: int, total: int) -> dict:
    d = date.fromisoformat(day)
    glow, accent = DAY_COLOURS.get(d.weekday(), DAY_COLOURS[4])
    where = e["venue"] + (f", {e['city']}" if e.get("city") not in (None, "", "Helsinki", "Tampere",
                                                                      "Oulu", "Turku") else "")
    genres = " · ".join((e.get("genres") or [])[:3])
    name = gig_name(e)
    # The band name sits just above y=1080, the venue just below it.
    base = (f'<div class="abs" style="top:170px;font-size:40px;font-weight:800;color:{accent};letter-spacing:5px">'
            f'{SHORT_DAYS[d.weekday()].upper()} {fmt(d)}'
            f'<span style="float:right;color:#9ca3af;font-weight:600">{number}/{total}</span></div>'
            f'<div style="position:absolute;left:80px;top:1105px;width:14px;height:150px;background:{accent};border-radius:7px"></div>'
            f'<div class="abs" style="top:1100px;left:124px">'
            f'<div style="font-size:50px;color:#e5e7eb;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">'
            f'{html.escape(where)}</div>'
            + (f'<div style="font-size:38px;color:{accent};margin-top:12px">{html.escape(genres)}</div>' if genres else "")
            + '</div>')
    layer = (f'<div class="abs" style="bottom:860px;font-size:{band_size(name)}px;font-weight:900;'
             f'line-height:1.04;color:#ffffff;text-shadow:0 6px 30px rgba(0,0,0,.6);'
             f'display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden">'
             f'{html.escape(name)}</div>')
    return {"base": page(base, glow), "layer": page(layer, transparent=True),
            "dur": GIG_SECONDS, "into": "slideleft", "zoom": 0.05}


def end_card(more: int) -> dict:
    extra = (f'<div style="font-size:48px;color:#e5e7eb;margin-top:30px">+ {more} more gigs</div>'
             if more else "")
    body = (f'<div class="abs" style="top:560px">'
            f'<img src="{LOGO.as_uri()}" style="width:190px;height:190px;margin-bottom:40px">'
            f'<div style="font-size:44px;font-weight:700;color:#a855f7;letter-spacing:6px">ALL GIGS &amp; TICKETS</div>'
            f'<div style="font-size:110px;font-weight:900;color:#f3e8ff;margin-top:16px">darksuomi.fi</div>'
            f'{extra}'
            f'<div style="font-size:56px;color:#f472b6;margin-top:70px;font-weight:800">Which one are you going to?</div></div>')
    return {"base": page(body), "dur": 2.6, "into": "fadewhite", "zoom": 0.04}


def cards(city: str, friday: date) -> list[dict]:
    days = weekend_gigs(city, friday)
    if not days:
        return []
    total = sum(map(len, days.values()))
    shown = pick_gigs(days)
    n_shown = sum(map(len, shown.values()))
    out = [punch("THIS", "#f3e8ff"), punch("WEEKEND", "#c084fc"), city_card(city, friday, total)]
    number = 0
    for day, gigs in shown.items():
        out.append(day_card(day))
        for e in gigs:
            number += 1
            out.append(gig_card(e, day, number, n_shown))
    out.append(end_card(total - n_shown))
    return out


# --- Rendering -------------------------------------------------------------

def screenshot(browser: str, html_file: Path, png: Path, profile: Path) -> None:
    subprocess.run([browser, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                    "--force-device-scale-factor=1", "--no-first-run", "--no-sandbox",
                    "--default-background-color=00000000",
                    f"--user-data-dir={profile}", f"--window-size={W},{H}",
                    f"--screenshot={png}", html_file.as_uri()],
                   check=True, capture_output=True, timeout=120)
    for _ in range(60):  # Edge on Windows may return before writing
        if png.exists() and png.stat().st_size > 0:
            return
        time.sleep(0.5)
    raise SystemExit(f"The browser didn't write {png.name}.")


def ffmpeg_exe() -> str:
    if path := shutil.which("ffmpeg"):
        return path
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        raise SystemExit("No ffmpeg: install it or `pip install imageio-ffmpeg`.")


TRANSITION = {"cut": 0.04, "slideleft": 0.22, "fadewhite": 0.18}


def clip(base: Path, layer: Path | None, dur: float, zoom: float, out: Path) -> None:
    """One card as a short clip: the card zooming in, the band name sliding
    in from the right (ease-out) and fading in."""
    ff = ffmpeg_exe()
    frames = int(round(dur * FPS))
    args = [ff, "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}",
            "-i", str(base)]
    if layer:
        args += ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", str(layer)]
        graph = ("[1:v]format=rgba,fade=t=in:st=0:d=0.22:alpha=1[l];"
                 "[0:v][l]overlay=x='520*pow(1-min(t/0.38,1),3)':y=0:eval=frame:format=auto[c];[c]")
    else:
        graph = "[0:v]"
    graph += (f"scale={W * 2}:{H * 2},zoompan=z='1+{zoom}*on/{frames}':"
              f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS},"
              f"format=yuv420p,setsar=1[v]")
    args += ["-filter_complex", graph, "-map", "[v]", "-frames:v", str(frames),
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p", str(out)]
    subprocess.run(args, check=True)


def join(clips: list[Path], plan: list[dict], out: Path) -> float:
    """The clips one after another, each coming in with its transition."""
    args = [ffmpeg_exe(), "-y", "-loglevel", "error"]
    for c in clips:
        args += ["-i", str(c)]
    parts, last, length = [], "0:v", plan[0]["dur"]
    for i in range(1, len(clips)):
        kind = plan[i]["into"]
        d = TRANSITION[kind]
        name = "fade" if kind == "cut" else kind
        parts.append(f"[{last}][{i}:v]xfade=transition={name}:duration={d}:offset={length - d:.3f}[x{i}]")
        last, length = f"x{i}", length + plan[i]["dur"] - d
    args += ["-filter_complex", ";".join(parts), "-map", f"[{last}]",
             "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
             "-r", str(FPS), "-movflags", "+faststart", str(out)]
    subprocess.run(args, check=True)
    return length


# --- Caption, email --------------------------------------------------------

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

    plan = cards(city, friday)
    if not plan:
        print(f"No gigs in {city} for the weekend of {fmt(friday)}: no video.")
        return None
    folder = OUT_DIR / friday.isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    browser = find_browser()
    video = folder / f"{city}.mp4"
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        clips = []
        for i, card in enumerate(plan):
            pictures = {}
            for kind in ("base", "layer"):
                if not card.get(kind):
                    continue
                html_file = tmp_dir / f"{i}-{kind}.html"
                html_file.write_text(card[kind], encoding="utf-8")
                raw = tmp_dir / f"{i}-{kind}-raw.png"
                screenshot(browser, html_file, raw, tmp_dir / "profile")
                png = tmp_dir / f"{i}-{kind}.png"
                with Image.open(raw) as im:
                    im = im.crop((0, 0, W, H))
                    (im.convert("RGBA") if kind == "layer" else im.convert("RGB")).save(png)
                pictures[kind] = png
            out = tmp_dir / f"{i}.mp4"
            clip(pictures["base"], pictures.get("layer"), card["dur"], card["zoom"], out)
            clips.append(out)
        seconds = join(clips, plan, video)
    days = weekend_gigs(city, friday)
    text = caption(city, friday, days)
    (folder / f"{city}-caption.txt").write_text(text + "\n", encoding="utf-8")
    print(f"✓ {video.relative_to(ROOT)}: {len(plan)} cards, {seconds:.0f} s, "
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
