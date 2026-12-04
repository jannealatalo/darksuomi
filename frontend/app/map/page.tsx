import type { Metadata } from "next";
import Link from "next/link";
import "maplibre-gl/dist/maplibre-gl.css";
import coords from "../../data/venue-coords.json";
import festivalCoords from "../../data/festival-coords.json";
import { CITIES } from "../../lib/cities";
import { getAllEvents, getEvents, isExcludedByGenre, scrapeDay } from "../../lib/events";
import { FESTIVALS } from "../../lib/festivals";
import { VENUE_LINKS } from "../../lib/links";
import SiteFooter from "../SiteFooter";
import GigMap, { type MapFestival, type MapGig, type MapVenue } from "./GigMap";
import "./map.css";

export const metadata: Metadata = {
  title: "Gig map – Dark Suomi",
  description:
    "Where the gigs are: venues in Helsinki–Espoo, Tampere, Oulu and Turku on a map, with the gigs on each venue for the day you pick.",
};

const LINK = "text-pink-300 hover:text-amber-200";
/** Days before the scrape day whose gigs are sent to the page, so the map can step back. */
const PAST_DAYS = 7;
/** Days after the scrape day whose gigs are sent to the page. */
const WINDOW_DAYS = 14;

function daysAfter(day: string, n: number): string {
  const d = new Date(`${day}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

/** The gigs of the visible city lists from `from` to `until`, by venue name, as the gig lists show them by default. */
function gigsByVenue(from: string, until: string): Map<string, MapGig[]> {
  const byVenue = new Map<string, MapGig[]>();
  for (const city of CITIES) {
    for (const e of getAllEvents(city.key)) {
      const day = e.date.slice(0, 10);
      if (day < from || day > until || e.status === "cancelled" || isExcludedByGenre(e)) continue;
      const gig: MapGig = {
        id: e.id,
        artist: e.artist,
        date: e.date,
        ticketUrl: e.ticketUrl,
        ...(e.status ? { status: e.status } : {}),
        ...(e.age ? { age: e.age } : {}),
      };
      byVenue.set(e.venue, [...(byVenue.get(e.venue) ?? []), gig]);
    }
  }
  for (const list of byVenue.values()) list.sort((a, b) => a.date.localeCompare(b.date));
  return byVenue;
}

/** The venue coordinates from frontend/data/venue-coords.json (see geocode_venues.py). */
function placedVenues(from: string, until: string): { venues: MapVenue[]; unplaced: string[] } {
  const gigs = gigsByVenue(from, until);
  // Each venue's first gig after the days the page sends, for a venue with none on the day picked.
  const later = new Map<string, MapGig>();
  for (const city of CITIES) {
    for (const e of getEvents(city.key)) {
      if (e.date.slice(0, 10) <= until || e.status === "cancelled" || isExcludedByGenre(e)) continue;
      if (later.has(e.venue)) continue;
      later.set(e.venue, {
        id: e.id,
        artist: e.artist,
        date: e.date,
        ticketUrl: e.ticketUrl,
        ...(e.status ? { status: e.status } : {}),
        ...(e.age ? { age: e.age } : {}),
      });
    }
  }
  // The city list each venue is in, for the region buttons.
  const regionOf = new Map<string, string>();
  for (const city of CITIES) {
    for (const e of getAllEvents(city.key)) {
      if (!regionOf.has(e.venue)) regionOf.set(e.venue, city.key);
    }
  }
  const places = coords as Record<string, { lat: number | null; lon: number | null }>;
  const venues: MapVenue[] = [];
  const unplaced: string[] = [];
  for (const [name, place] of Object.entries(places)) {
    if (place.lat == null || place.lon == null) {
      unplaced.push(name);
      continue;
    }
    venues.push({
      name,
      lat: place.lat,
      lon: place.lon,
      href: VENUE_LINKS[name] ?? null,
      region: regionOf.get(name) ?? "helsinki",
      gigs: gigs.get(name) ?? [],
      laterGig: later.get(name) ?? null,
    });
  }
  return { venues, unplaced: unplaced.sort((a, b) => a.localeCompare(b, "fi")) };
}

/** The region a festival's city belongs to; Espoo and Vantaa count as Helsinki. Others show on All Finland only. */
const HELSINKI_AREA = ["Helsinki", "Espoo", "Vantaa", "Tuusula", "Kirkkonummi"];
function festivalRegion(city: string): string {
  if (HELSINKI_AREA.includes(city)) return "helsinki";
  if (city === "Tampere") return "tampere";
  if (city === "Oulu") return "oulu";
  if (city === "Turku") return "turku";
  return "other";
}

/** The festivals with a place on the map, and the names of those without one (see geocode_festivals.py). */
function placedFestivals(): { festivals: MapFestival[]; unplaced: string[] } {
  const places = festivalCoords as Record<string, { lat: number | null; lon: number | null }>;
  const festivals: MapFestival[] = [];
  const unplaced: string[] = [];
  for (const f of FESTIVALS) {
    const place = places[f.key];
    if (!place || place.lat == null || place.lon == null) {
      unplaced.push(f.name);
      continue;
    }
    festivals.push({
      key: f.key,
      name: f.name,
      city: f.city,
      place: f.place,
      lat: place.lat,
      lon: place.lon,
      region: festivalRegion(f.city),
      days: f.days,
      acts: f.acts,
      site: f.site,
      tickets: f.tickets ?? null,
      note: f.note ?? null,
    });
  }
  return { festivals, unplaced: unplaced.sort((a, b) => a.localeCompare(b, "fi")) };
}

/** Venues and festivals on a map, with the gigs of the day picked: the gig lists' cities in one view. */
export default function MapPage() {
  const firstDay = daysAfter(scrapeDay, -PAST_DAYS);
  const lastDay = daysAfter(scrapeDay, WINDOW_DAYS);
  const { venues, unplaced } = placedVenues(firstDay, lastDay);
  const { festivals, unplaced: unplacedFestivals } = placedFestivals();
  return (
    <main className="min-h-screen bg-black text-gray-300">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 py-10">
        <p className="mb-6 text-sm">
          <Link href="/" className={LINK}>← Upcoming gigs</Link>
          <span className="text-gray-500"> · </span>
          <Link href="/festivals" className={LINK}>Festivals</Link>
        </p>
        <header className="mb-6">
          <h1 className="text-3xl sm:text-4xl font-black text-white">Gig map</h1>
          <p className="mt-2 text-sm text-gray-400">
            Venues in Helsinki–Espoo, Tampere, Oulu and Turku. Pick a day, then click a venue to see its gigs.
          </p>
        </header>
        <GigMap
          venues={venues}
          festivals={festivals}
          scrapeDay={scrapeDay}
          firstDay={firstDay}
          lastDay={lastDay}
          unplaced={unplaced}
          unplacedFestivals={unplacedFestivals}
        />
      </div>
      <SiteFooter />
    </main>
  );
}
