import type { CityKey } from "../lib/cities";

/** A band on the bill, from the band directory (see withBandInfo). */
export type GigBand = {
  name: string;
  /** The band in its city's directory, /bands#band-<slug> */
  href: string;
  links: Partial<Record<string, string>>;
};

export type Event = {
  id: number;
  /** Event title as listed by the venue. */
  artist: string;
  venue: string;
  city: string;
  /** Which city site lists the gig (set on the combined past gigs page). */
  site?: CityKey;
  date: string;
  ticketUrl: string;
  /** The gig's own page where the scraper found it (usually the venue's site). */
  eventUrl?: string;
  /** Artist names parsed from the title (added by genres.py). */
  artists?: string[];
  /** Genre tags, strongest first (added by genres.py). */
  genres?: string[];
  /** Band stage times, e.g. [{ time: "21:45", name: "Amorphis" }]. */
  schedule?: { time: string; name: string }[];
  /** A short notice shown under the gig, e.g. a festival's unknown day split. */
  note?: string;
  /** Set when the listed time is the start time, not doors ("19:00"). */
  starts?: string;
  /** Age limit as the venue writes it ("K-18", "Ikärajaton", ...). */
  age?: string;
  /** Ticket price as the venue writes it ("14€", "Vapaa pääsy!", ...). */
  price?: string;
  /** Ticket sales, from the venue listing; absent while on sale. */
  status?: "sold out" | "cancelled" | "postponed";
  /** Directory entries of the bands on the bill (upcoming gigs only). */
  bands?: GigBand[];
};
