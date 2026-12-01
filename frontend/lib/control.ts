/**
 * Data for the hidden control room page (/control): every scheduled job and
 * how the scrapers are doing, from the data the nightly job commits.
 *
 *   data/scraper-health.json  per venue: highest event id and the last day a
 *                             new gig appeared (scraper_health.py)
 *   data/scraper-runs.json    each night's failed steps, last 14 nights
 *   data/updates.json         new gigs and releases per night (changelog.py)
 */
import health from "../data/scraper-health.json";
import runs from "../data/scraper-runs.json";
import releaseData from "../data/releases.json";
import bandData from "../data/bands.json";
import ouluBandData from "../data/oulu/bands.json";
import tampereBandData from "../data/tampere/bands.json";
import turkuBandData from "../data/turku/bands.json";
import festivalBandData from "../data/festival-bands.json";
import { FESTIVALS, FESTIVALS_UPDATED, PAST_FESTIVALS, type Festival } from "./festivals";
import { CITIES, type CityKey } from "./cities";
import { getEvents, scrapeDay } from "./events";
import { getShows } from "./standup";
import { getUpdates } from "./updates";

export const REPO = "jannealatalo/darksuomi";
export const ACTIONS_URL = `https://github.com/${REPO}/actions`;

/** A scheduled job. `workflow` = its GitHub Actions file (for the live status). */
export type Job = {
  name: string;
  what: string;
  /** Cron in UTC ("15 22 * * *"); several = backups. Empty: runs inside another job. */
  crons: string[];
  /**
   * Upstash QStash schedule in Helsinki time ("15 0 * * *"): it calls GitHub's
   * workflow_dispatch API on time, as GitHub's own crons run late or not at
   * all. The crons above are then backups that skip work already done.
   */
  qstash?: string;
  workflow?: string;
  /** Runs inside the nightly scrape on these weekdays only (0 = Sun). */
  inside?: string;
  where: "GitHub" | "This PC";
};

export const JOBS: Job[] = [
  { name: "Nightly scrape", what: "All venue scrapers, festivals, genres, setlists, playlists, bands, releases, updates log, emails, Discord, health report",
    crons: ["15 22 * * *", "47 1 * * *"], qstash: "15 0 * * *", workflow: "nightly-scrape.yml", where: "GitHub" },
  { name: "Festivals across Finland", what: "festivals.py → /festivals: festival sites + Tuska/Flow/Ruisrock… scrapers; festival days to city gig lists",
    crons: [], inside: "Nightly scrape", where: "GitHub" },
  { name: "Festival acts → band directory", what: "genres.py --festivals looks up line-ups; bands.py lists them on /bands",
    crons: [], inside: "Nightly scrape", where: "GitHub" },
  { name: "Stand-up shows", what: "standup.py → /standup (venue scrapes + Helsinki/Espoo event APIs)",
    crons: [], inside: "Nightly scrape", where: "GitHub" },
  { name: "Gothic Events Finland", what: "Blog calendar: Varjobaari etc. (feed fallback when Google blocks)",
    crons: [], inside: "Nightly scrape", where: "GitHub" },
  { name: "Hellsinki Metal Festival", what: "Line-up from the festival's news posts",
    crons: [], inside: "Nightly scrape, Mondays", where: "GitHub" },
  { name: "Release radar", what: "MusicBrainz albums & EPs, 6 min per night",
    crons: [], inside: "Nightly scrape", where: "GitHub" },
  { name: "Instagram weekly post", what: "GIGS THIS WEEK carousel to @darksuomievents",
    crons: ["23 7 * * 1", "53 9 * * 1"], qstash: "23 9 * * 1", workflow: "instagram-weekly.yml", where: "GitHub" },
  { name: "TikTok weekend video", what: "THIS WEEKEND video emailed to the owner",
    crons: ["37 9 * * 4"], workflow: "tiktok-weekly.yml", where: "GitHub" },
  { name: "Instagram follows", what: "Follows gig bands as @darksuomievents (max 40/day)",
    crons: ["0 12 * * *"], where: "This PC" },
];

export type VenueStatus = {
  city: string;
  venue: string;
  upcoming: number;
  lastNew: string;
  daysQuiet: number;
};

const daysBetween = (a: string, b: string) =>
  Math.round((Date.parse(b) - Date.parse(a)) / 86_400_000);

/** Every venue the nightly health check knows, with its upcoming gigs. */
export function venueBoard(): { city: string; venues: VenueStatus[] }[] {
  const upcoming = new Map<string, number>();
  for (const city of CITIES) {
    for (const e of getEvents(city.key as CityKey)) {
      const key = `${city.key}/${e.venue}`;
      upcoming.set(key, (upcoming.get(key) ?? 0) + 1);
    }
  }
  const byCity = new Map<string, VenueStatus[]>();
  for (const [key, v] of Object.entries(health as Record<string, { maxId: number; lastNew: string }>)) {
    const [city, ...rest] = key.split("/");
    const list = byCity.get(city) ?? [];
    list.push({ city, venue: rest.join("/"), upcoming: upcoming.get(key) ?? 0, lastNew: v.lastNew,
      daysQuiet: daysBetween(v.lastNew, scrapeDay) });
    byCity.set(city, list);
  }
  return CITIES.filter((c) => byCity.has(c.key)).map((c) => ({
    city: c.name,
    venues: byCity.get(c.key)!.sort((a, b) => b.upcoming - a.upcoming || a.venue.localeCompare(b.venue)),
  }));
}

export type FestivalStatus = {
  key: string;
  name: string;
  city: string;
  start: string;
  acts: number;
  lineupChanged: string;
  /** ok: line-up out · empty: no acts yet · failed: its site failed last night · past: over */
  state: "ok" | "empty" | "failed" | "past";
};

/** Every festival on /festivals, coming up first, then the ones that are over. */
export function festivalBoard(): FestivalStatus[] {
  // festivals.py's step reports the sites that failed by name.
  const failedText = (nights().at(-1)?.failed ?? [])
    .filter((f) => /festival/i.test(f.step))
    .map((f) => f.reason)
    .join(" ");
  const row = (f: Festival): FestivalStatus => ({
    key: f.key, name: f.name, city: f.city, start: f.days[0], acts: f.acts.length,
    lineupChanged: f.lineupChanged,
    state: f.past ? "past" : failedText.includes(f.name) ? "failed" : f.acts.length ? "ok" : "empty",
  });
  return [...FESTIVALS.map(row), ...PAST_FESTIVALS.map(row)];
}

/** Bands in the directory: every city's and the festivals', counted once. */
function directoryBands(): number {
  const names = new Set<string>();
  for (const data of [bandData, tampereBandData, ouluBandData, turkuBandData, festivalBandData]) {
    for (const [key, b] of Object.entries(data as Record<string, { display?: string }>)) {
      names.add((b.display || key).toLocaleLowerCase("fi"));
    }
  }
  return names.size;
}

export type Night = { date: string; failed: { step: string; reason: string }[] };

export function nights(): Night[] {
  return (runs as { nights: Night[] }).nights;
}

/** New gigs per night (shown + hidden by the genre filter), oldest first. */
export function newGigsPerNight(count = 14): { date: string; shown: number; hidden: number; releases: number }[] {
  return getUpdates()
    .slice(0, count)
    .map((d) => ({
      date: d.day,
      shown: d.gigs.length,
      hidden: Object.values(d.hidden).reduce((a, n) => a + (n ?? 0), 0),
      releases: d.releases?.length ?? 0,
    }))
    .reverse();
}

/** The latest new gigs and releases, newest first. */
export function feed(limit = 14): { day: string; kind: "gig" | "release"; text: string; where: string }[] {
  const out: { day: string; kind: "gig" | "release"; text: string; where: string }[] = [];
  for (const d of getUpdates()) {
    for (const r of d.releases ?? []) out.push({ day: d.day, kind: "release", text: `${r.band} – ${r.title}`, where: r.type });
    for (const g of d.gigs) out.push({ day: d.day, kind: "gig", text: g.artist, where: g.venue });
    if (out.length >= limit) break;
  }
  return out.slice(0, limit);
}

export function totals() {
  const gigs = CITIES.map((c) => ({ city: c.name, n: getEvents(c.key as CityKey).length }));
  const week = newGigsPerNight(7);
  return {
    gigs,
    upcoming: gigs.reduce((a, c) => a + c.n, 0),
    venues: Object.keys(health).length,
    standup: getShows().length,
    releases: (releaseData as { releases: unknown[] }).releases.length,
    bands: directoryBands(),
    festivals: FESTIVALS.length,
    festivalActs: FESTIVALS.reduce((a, f) => a + f.acts.length, 0),
    festivalsUpdated: FESTIVALS_UPDATED,
    newThisWeek: week.reduce((a, d) => a + d.shown + d.hidden, 0),
    lastNight: nights().at(-1) ?? null,
  };
}
