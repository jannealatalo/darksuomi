import data from "../data/festivals.json";

/** One festival on /festivals (written nightly by festivals.py). */
export type Festival = {
  key: string;
  name: string;
  city: string;
  place: string;
  /** Festival days, ISO dates. */
  days: string[];
  /** Every announced act, in the festival's own order. */
  acts: string[];
  /** Acts per day, once the festival has given its day split. */
  byDay: Record<string, string[]> | null;
  site: string;
  tickets: string | null;
  instagram: string | null;
  facebook?: string | null;
  note?: string | null;
  /** When the line-up last changed (ISO date). */
  lineupChanged: string;
  /** Over: shown under "Already happened" until the next edition is out. */
  past?: boolean;
};

const ALL = (data as { updated: string; festivals: Festival[] }).festivals;
/** Coming up, in date order. */
export const FESTIVALS = ALL.filter((f) => !f.past);
/** Already over, most recent first. */
export const PAST_FESTIVALS = ALL.filter((f) => f.past).reverse();
export const FESTIVALS_UPDATED = (data as { updated: string }).updated;

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
  "September", "October", "November", "December"];

function parts(iso: string) {
  const [y, m, d] = iso.split("-").map(Number);
  return { y, m, d, wd: new Date(Date.UTC(y, m - 1, d)).getUTCDay() };
}

/** "Thu–Sat 29.–31.7.2027" (or "Sat 12.6.2027"). */
export function festivalDates(days: string[]): string {
  const a = parts(days[0]);
  const b = parts(days[days.length - 1]);
  if (days.length === 1) return `${WEEKDAYS[a.wd]} ${a.d}.${a.m}.${a.y}`;
  const from = a.m === b.m ? `${a.d}.` : `${a.d}.${a.m}.`;
  return `${WEEKDAYS[a.wd]}–${WEEKDAYS[b.wd]} ${from}–${b.d}.${b.m}.${b.y}`;
}

/** "Fri 30.7." */
export function dayLabel(iso: string): string {
  const p = parts(iso);
  return `${WEEKDAYS[p.wd]} ${p.d}.${p.m}.`;
}

/** "1.12.2026" */
export function fiDate(iso: string): string {
  const p = parts(iso);
  return `${p.d}.${p.m}.${p.y}`;
}

/** Festivals grouped by the month they start in, in date order. */
export function festivalsByMonth(): { month: string; festivals: Festival[] }[] {
  const groups: { month: string; festivals: Festival[] }[] = [];
  for (const f of FESTIVALS) {
    const p = parts(f.days[0]);
    const month = `${MONTHS[p.m - 1]} ${p.y}`;
    const last = groups[groups.length - 1];
    if (last?.month === month) last.festivals.push(f);
    else groups.push({ month, festivals: [f] });
  }
  return groups;
}
