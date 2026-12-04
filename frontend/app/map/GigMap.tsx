"use client";

import { useEffect, useRef, useState } from "react";
import type { Map as MapLibreMap, Popup } from "maplibre-gl";

/** One gig in the days the map shows, as the map needs it. */
export type MapGig = {
  id: number;
  artist: string;
  /** "2026-12-10T19:00:00", or "...T00:00:00" when no time is listed. */
  date: string;
  ticketUrl: string;
  status?: string;
  age?: string;
};

/** A venue with a place on the map, and its gigs in the days the map shows. */
export type MapVenue = {
  name: string;
  lat: number;
  lon: number;
  href: string | null;
  /** The city site whose gig list the venue is in: "helsinki", "tampere", "oulu" or "turku". */
  region: string;
  gigs: MapGig[];
  /** The venue's first gig after the days the map has, for when there is none on the day picked. */
  laterGig: MapGig | null;
};

/** A festival with a place on the map. Its days are fixed, so it shows on every day. */
export type MapFestival = {
  key: string;
  name: string;
  city: string;
  place: string;
  lat: number;
  lon: number;
  /** As for venues: "helsinki", "tampere", "oulu", "turku", or "other" (shown on All Finland only). */
  region: string;
  days: string[];
  acts: string[];
  site: string;
  tickets: string | null;
  note: string | null;
};

/** OpenFreeMap's light grey "positron" style: OpenStreetMap data, no API key. */
const STYLE = "https://tiles.openfreemap.org/styles/positron";
const FINLAND_CENTRE: [number, number] = [25.0, 62.6];

/** The buttons above the map: which venues to zoom to. */
const REGIONS: { key: string; label: string }[] = [
  { key: "helsinki", label: "Helsinki & Espoo" },
  { key: "tampere", label: "Tampere" },
  { key: "oulu", label: "Oulu" },
  { key: "turku", label: "Turku" },
  { key: "all", label: "All Finland" },
];

const DAY_BUTTON =
  "rounded border border-purple-700 bg-purple-900/60 px-2.5 py-1 text-xs font-semibold text-purple-100 " +
  "transition-colors hover:bg-purple-700 hover:text-white " +
  "disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:bg-purple-900/60 disabled:hover:text-purple-100";

type MapLib = typeof import("maplibre-gl");

/** Anything on the map with a region: a venue or a festival. */
type Placed = { region: string; lat: number; lon: number };

function inRegion<T extends Placed>(list: T[], region: string): T[] {
  return region === "all" ? list : list.filter((p) => p.region === region);
}

/** Zoom so that the given places are all in view. */
function fitTo(map: MapLibreMap, lib: MapLib, list: Placed[], animate: boolean) {
  if (!list.length) return;
  const bounds = new lib.LngLatBounds();
  for (const place of list) bounds.extend([place.lon, place.lat]);
  // The bottom padding keeps the southern markers clear of the attribution bar.
  map.fitBounds(bounds, {
    padding: { top: 56, bottom: 96, left: 56, right: 56 },
    maxZoom: 12,
    duration: animate ? 600 : 0,
  });
}

/** The venues and festivals at one spot on the map. */
type SpotData = { lat: number; lon: number; venues: MapVenue[]; festivals: MapFestival[] };
/** One marker on the map, for everything at its spot. */
type Spot = SpotData & { el: HTMLButtonElement; badge: HTMLSpanElement; popup: Popup };

/** Items this close (metres) share one marker: venues in one building, festivals on one site. */
const SAME_SPOT_METRES = 250;

function metresBetween(a: { lat: number; lon: number }, b: { lat: number; lon: number }): number {
  const dy = (a.lat - b.lat) * 111_320;
  const dx = (a.lon - b.lon) * 111_320 * Math.cos((((a.lat + b.lat) / 2) * Math.PI) / 180);
  return Math.hypot(dx, dy);
}

/** Groups the venues and festivals that sit within SAME_SPOT_METRES of a spot's first item. */
function groupSpots(venues: MapVenue[], festivals: MapFestival[]): SpotData[] {
  const spots: SpotData[] = [];
  const spotFor = (p: { lat: number; lon: number }): SpotData => {
    let spot = spots.find((s) => metresBetween(s, p) <= SAME_SPOT_METRES);
    if (!spot) {
      spot = { lat: p.lat, lon: p.lon, venues: [], festivals: [] };
      spots.push(spot);
    }
    return spot;
  };
  for (const venue of venues) spotFor(venue).venues.push(venue);
  for (const festival of festivals) spotFor(festival).festivals.push(festival);
  return spots;
}

/** Today in Finland by the visitor's clock (YYYY-MM-DD). */
function clockDay(): string {
  return new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Helsinki" });
}

/** The day `n` days after a YYYY-MM-DD day (`n` may be negative). */
function addDays(day: string, n: number): string {
  const d = new Date(`${day}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

/** "Thu 10.12." for a YYYY-MM-DD day. */
function dayLabel(day: string): string {
  const d = new Date(`${day}T12:00:00Z`);
  const weekday = d.toLocaleDateString("en-GB", { timeZone: "UTC", weekday: "short" });
  return `${weekday} ${d.getUTCDate()}.${d.getUTCMonth() + 1}.`;
}

function gigsOn(venue: MapVenue, day: string): MapGig[] {
  return venue.gigs.filter((g) => g.date.slice(0, 10) === day);
}

/** "19:00" for a gig whose listing has a time; "" otherwise. */
function timeOf(gig: MapGig): string {
  const t = gig.date.slice(11, 16);
  return t && t !== "00:00" ? t : "";
}

/** The venue's next gig after `day`: from the days on the page, else its first gig after them. */
function nextGigAfter(venue: MapVenue, day: string): MapGig | null {
  const onPage = venue.gigs.find((g) => g.date.slice(0, 10) > day);
  if (onPage) return onPage;
  return venue.laterGig && venue.laterGig.date.slice(0, 10) > day ? venue.laterGig : null;
}

/** A venue's part of a popup: its gigs on `day`, built with DOM nodes (no HTML from the data). */
function venueSection(venue: MapVenue, day: string, isToday: boolean): HTMLDivElement {
  const root = document.createElement("div");
  root.className = "gig-popup";

  const name = document.createElement("p");
  name.className = "gig-popup-venue";
  if (venue.href) {
    const link = document.createElement("a");
    link.href = venue.href;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = venue.name;
    name.append(link);
  } else {
    name.textContent = venue.name;
  }
  root.append(name);

  const gigs = gigsOn(venue, day);
  const when = document.createElement("p");
  when.className = "gig-popup-day";
  if (gigs.length) {
    when.textContent = isToday ? `Today, ${dayLabel(day)}` : dayLabel(day);
  } else {
    when.textContent = isToday ? "No gigs here today." : `No gigs here on ${dayLabel(day)}.`;
  }
  root.append(when);

  if (gigs.length) {
    const list = document.createElement("ul");
    list.className = "gig-popup-list";
    for (const gig of gigs) {
      const item = document.createElement("li");
      const time = document.createElement("span");
      time.className = "gig-popup-time";
      time.textContent = timeOf(gig);
      const title = document.createElement("a");
      title.href = gig.ticketUrl;
      title.target = "_blank";
      title.rel = "noopener noreferrer";
      title.className = "gig-popup-artist";
      title.textContent = gig.artist;
      item.append(time, title);
      const meta = [gig.age, gig.status && gig.status.toUpperCase()].filter(Boolean).join(" · ");
      if (meta) {
        const note = document.createElement("span");
        note.className = "gig-popup-meta";
        note.textContent = meta;
        item.append(note);
      }
      list.append(item);
    }
    root.append(list);
  }

  // No gig on this day: the venue's next gig, if it has one.
  const next = gigs.length ? null : nextGigAfter(venue, day);
  if (next) {
    const label = document.createElement("p");
    label.className = "gig-popup-next";
    const time = timeOf(next);
    label.textContent = `Next gig: ${dayLabel(next.date.slice(0, 10))}${time ? ` ${time}` : ""}`;
    const nextList = document.createElement("ul");
    nextList.className = "gig-popup-list";
    const item = document.createElement("li");
    const title = document.createElement("a");
    title.href = next.ticketUrl;
    title.target = "_blank";
    title.rel = "noopener noreferrer";
    title.className = "gig-popup-artist";
    title.textContent = next.artist;
    item.append(title);
    nextList.append(item);
    root.append(label, nextList);
  }
  return root;
}

/** "Sat 10.7. – Mon 12.7. 2027" for a festival's days. */
function festivalDates(f: MapFestival): string {
  const first = f.days[0];
  const last = f.days[f.days.length - 1];
  const year = first.slice(0, 4);
  return first === last ? `${dayLabel(first)} ${year}` : `${dayLabel(first)} – ${dayLabel(last)} ${year}`;
}

/** A festival's part of a popup: its dates, line-up and links; `on` when `day` is one of its days. */
function festivalSection(f: MapFestival, day: string, on: boolean): HTMLDivElement {
  const root = document.createElement("div");
  root.className = "gig-popup gig-popup-festival";

  const name = document.createElement("p");
  name.className = "gig-popup-venue";
  const site = document.createElement("a");
  site.href = f.site;
  site.target = "_blank";
  site.rel = "noopener noreferrer";
  site.textContent = f.name;
  name.append(site);
  root.append(name);

  const when = document.createElement("p");
  when.className = "gig-popup-day";
  when.textContent = `${festivalDates(f)} · ${f.place}`;
  root.append(when);

  if (on) {
    const onDay = document.createElement("p");
    onDay.className = "gig-popup-on";
    onDay.textContent = `Festival day: ${dayLabel(day)}`;
    root.append(onDay);
  }

  const acts = document.createElement("p");
  acts.className = "gig-popup-acts";
  acts.textContent = f.acts.length ? f.acts.join(" · ") : "Line-up not announced yet.";
  root.append(acts);

  if (f.note) {
    const note = document.createElement("p");
    note.className = "gig-popup-day";
    note.textContent = f.note;
    root.append(note);
  }

  if (f.tickets) {
    const links = document.createElement("p");
    links.className = "gig-popup-links";
    const tickets = document.createElement("a");
    tickets.href = f.tickets;
    tickets.target = "_blank";
    tickets.rel = "noopener noreferrer";
    tickets.textContent = "Tickets";
    links.append(tickets);
    root.append(links);
  }
  return root;
}

/** The popup for a spot: every venue there, then every festival shown, with a rule between them. */
function spotBody(spot: Spot, day: string, isToday: boolean, showFestivals: boolean): HTMLDivElement {
  const root = document.createElement("div");
  const parts: HTMLElement[] = [
    ...spot.venues.map((v) => venueSection(v, day, isToday)),
    ...(showFestivals ? spot.festivals.map((f) => festivalSection(f, day, f.days.includes(day))) : []),
  ];
  parts.forEach((part, i) => {
    if (i > 0) {
      const rule = document.createElement("hr");
      rule.className = "gig-popup-divider";
      root.append(rule);
    }
    root.append(part);
  });
  return root;
}

/**
 * Shows `day` on a spot's marker and in its popup: the venues' gigs that day, or for festivals
 * a star, or how many venues and festivals share the spot.
 */
function refreshSpot(spot: Spot, day: string, today: string, showFestivals: boolean) {
  const isToday = day === today;
  const festivals = showFestivals ? spot.festivals : [];
  const items = spot.venues.length + festivals.length;
  const gigCount = spot.venues.reduce((n, v) => n + gigsOn(v, day).length, 0);
  const festivalsOn = festivals.filter((f) => f.days.includes(day));

  // maplibregl-marker is what places a marker on the map (absolute position); the rest is ours.
  // A spot with a festival shown is amber, even when venues share it; venue-only spots are green or grey.
  const classes = ["maplibregl-marker", festivals.length > 0 ? "fest-marker" : "gig-marker"];
  if (items === 0) classes.push("is-hidden");
  if (gigCount > 0) classes.push("is-live");
  if (festivalsOn.length > 0) classes.push("is-on");
  if (items > 1) classes.push("is-cluster");
  spot.el.className = classes.join(" ");

  // Venues show their gigs that day; a spot with festivals shows a star, or how many items it holds.
  if (festivals.length === 0) spot.badge.textContent = gigCount ? String(gigCount) : "";
  else if (items === 1) spot.badge.textContent = "★";
  else spot.badge.textContent = String(items);

  const names = [...spot.venues.map((v) => v.name), ...festivals.map((f) => f.name)];
  const when = isToday ? "today" : `on ${dayLabel(day)}`;
  const gigPart = spot.venues.length ? `, ${gigCount} gig${gigCount === 1 ? "" : "s"} ${when}` : "";
  spot.el.setAttribute("aria-label", names.join(", ") + gigPart);

  spot.popup.setDOMContent(spotBody(spot, day, isToday, showFestivals));
}

export default function GigMap({
  venues,
  festivals,
  scrapeDay,
  firstDay,
  lastDay,
  unplaced,
  unplacedFestivals,
}: {
  venues: MapVenue[];
  festivals: MapFestival[];
  /** The day of the last scrape: what the server renders, before the browser's clock is read. */
  scrapeDay: string;
  /** The first and last day with gigs on the page; the day buttons stay inside them. */
  firstDay: string;
  lastDay: string;
  /** Venues in the gig lists that have no place on the map yet. */
  unplaced: string[];
  /** Festivals with no place on the map yet. */
  unplacedFestivals: string[];
}) {
  const container = useRef<HTMLDivElement>(null);
  const spots = useRef<Spot[]>([]);
  const [today, setToday] = useState(scrapeDay);
  // null means today; otherwise the day the previous/next buttons picked.
  const [chosen, setChosen] = useState<string | null>(null);
  const selected = chosen ?? today;
  // The region shown on load is Helsinki & Espoo, where most venues are close together.
  const [region, setRegion] = useState("helsinki");
  const regionNow = useRef("helsinki");
  const dayNow = useRef({ day: scrapeDay, today: scrapeDay });
  // Festival markers can be hidden; the toggle is on by default.
  const [showFestivals, setShowFestivals] = useState(true);
  const showNow = useRef(true);
  const mapRef = useRef<MapLibreMap | null>(null);
  const libRef = useRef<MapLib | null>(null);

  // The scrape day while the page loads (so server and browser match), then the real date.
  useEffect(() => {
    const now = clockDay();
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the clock is only known in the browser
    if (now > scrapeDay) setToday(now);
  }, [scrapeDay]);

  // Markers and popups show the selected day; changing day closes any open popup.
  useEffect(() => {
    dayNow.current = { day: selected, today };
    for (const spot of spots.current) {
      spot.popup.remove();
      refreshSpot(spot, selected, today, showNow.current);
    }
  }, [selected, today]);

  // A region button: zoom to its venues and, while shown, its festivals (once the map is there).
  useEffect(() => {
    regionNow.current = region;
    for (const spot of spots.current) spot.popup.remove();
    const map = mapRef.current;
    const lib = libRef.current;
    if (map && lib) {
      fitTo(map, lib, inRegion([...venues, ...(showNow.current ? festivals : [])], region), true);
    }
  }, [region, venues, festivals]);

  // The festival toggle: hides or shows the festival items, without moving the map.
  useEffect(() => {
    showNow.current = showFestivals;
    for (const spot of spots.current) {
      if (!showFestivals) spot.popup.remove();
      refreshSpot(spot, dayNow.current.day, dayNow.current.today, showFestivals);
    }
  }, [showFestivals]);

  useEffect(() => {
    let alive = true;
    let map: MapLibreMap | null = null;

    (async () => {
      // Loaded here, in the browser only, so the page itself stays small.
      const maplibre = await import("maplibre-gl");
      if (!alive || !container.current) return;
      // The map's worker is a file in node_modules; the bundler serves it from here.
      maplibre.setWorkerUrl(
        new URL("../../node_modules/maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url).href,
      );
      const created = new maplibre.Map({
        container: container.current,
        style: STYLE,
        center: FINLAND_CENTRE,
        zoom: 4.2,
        attributionControl: { compact: true },
        // The wheel scrolls the page; holding Ctrl (or ⌘) zooms the map.
        cooperativeGestures: true,
      });
      map = created;
      mapRef.current = created;
      libRef.current = maplibre;
      created.addControl(new maplibre.NavigationControl({ showCompass: false }), "top-right");
      fitTo(created, maplibre, inRegion([...venues, ...(showNow.current ? festivals : [])], regionNow.current), false);

      spots.current = groupSpots(venues, festivals).map((data) => {
        const el = document.createElement("button");
        el.type = "button";
        const badge = document.createElement("span");
        el.append(badge);
        const popup = new maplibre.Popup({ offset: 18, maxWidth: "320px", className: "gig-popup-frame" });
        new maplibre.Marker({ element: el }).setLngLat([data.lon, data.lat]).setPopup(popup).addTo(created);
        return { ...data, el, badge, popup } satisfies Spot;
      });
      for (const spot of spots.current) {
        refreshSpot(spot, dayNow.current.day, dayNow.current.today, showNow.current);
      }
    })();

    return () => {
      alive = false;
      spots.current = [];
      mapRef.current = null;
      libRef.current = null;
      map?.remove();
    };
  }, [venues, festivals]);

  const canPrev = selected > firstDay;
  const canNext = selected < lastDay;

  return (
    <div>
      <div role="group" aria-label="Zoom to a region" className="mb-3 flex flex-wrap gap-2">
        {REGIONS.map((r) => (
          <button
            key={r.key}
            type="button"
            aria-pressed={region === r.key}
            onClick={() => setRegion(r.key)}
            className={
              "rounded border px-2.5 py-1 text-xs font-semibold transition-colors " +
              (region === r.key
                ? "border-pink-400 bg-pink-700 text-white"
                : "border-purple-700 bg-purple-900/60 text-purple-100 hover:bg-purple-700 hover:text-white")
            }
          >
            {r.label}
          </button>
        ))}
        <button
          type="button"
          aria-pressed={showFestivals}
          onClick={() => setShowFestivals((v) => !v)}
          className={
            "rounded border px-2.5 py-1 text-xs font-semibold transition-colors " +
            (showFestivals
              ? "border-amber-300 bg-amber-500/80 text-gray-900"
              : "border-purple-700 bg-purple-900/60 text-purple-100 hover:bg-purple-700 hover:text-white")
          }
        >
          ★ Festivals
        </button>
      </div>

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <button
          type="button"
          className={DAY_BUTTON}
          disabled={!canPrev}
          onClick={() => setChosen(addDays(selected, -1))}
        >
          ← Previous day
        </button>
        <p className="min-w-[11rem] text-center text-sm text-gray-200" aria-live="polite">
          <span className="font-semibold text-white">{dayLabel(selected)}</span>
          {selected === today && <span className="ml-2 text-xs text-pink-300">today</span>}
        </p>
        <button
          type="button"
          className={DAY_BUTTON}
          disabled={!canNext}
          onClick={() => setChosen(addDays(selected, 1))}
        >
          Next day →
        </button>
        <button
          type="button"
          className={DAY_BUTTON}
          disabled={selected === today}
          onClick={() => setChosen(null)}
        >
          Today
        </button>
      </div>
      <p className="mb-3 text-xs text-gray-400">
        Green markers have gigs on the day shown, grey ones none; the number is how many. Amber circles are
        festivals (★), and a number counts the venues and festivals at that spot: click it to see them all.
      </p>

      <div
        ref={container}
        role="region"
        aria-label="Map of gig venues"
        className="h-[65vh] min-h-[420px] w-full overflow-hidden rounded-lg border border-gray-800"
      />
      {unplaced.length > 0 && (
        <p className="mt-4 text-xs text-gray-500">
          Venues not on the map yet: {unplaced.join(", ")}.
        </p>
      )}
      {unplacedFestivals.length > 0 && (
        <p className="mt-2 text-xs text-gray-500">
          Festivals not on the map yet: {unplacedFestivals.join(", ")}.
        </p>
      )}
    </div>
  );
}
