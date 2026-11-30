import updates from "../data/updates.json";
import type { CityKey } from "./cities";

/** A gig first found by one night's scrape (changelog.py -> data/updates.json). */
export type NewGig = {
  id: number;
  city: CityKey;
  artist: string;
  venue: string;
  /** The gig's town, e.g. "Espoo", "Tuusula". */
  place: string;
  date: string;
  genres: string[];
  status?: string;
};

/** An album or EP first seen on the release radar that night. */
export type NewRelease = {
  /** MusicBrainz release group id; /releases#release-<id>. */
  id: string;
  band: string;
  title: string;
  type: string;
  /** "2027-03-19", "2027-03" or "2027". */
  date: string;
  genres: string[];
};

export type UpdateDay = {
  /** The scrape's day, "2026-11-21". */
  day: string;
  gigs: NewGig[];
  releases?: NewRelease[];
  /** New gigs per city that the default genre filter hides. */
  hidden: Partial<Record<CityKey, number>>;
};

/** Days with new gigs, newest first. */
export function getUpdates(): UpdateDay[] {
  return updates as UpdateDay[];
}
