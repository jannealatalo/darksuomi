import type { Metadata } from "next";
import { withBandInfo } from "../../lib/bands";
import { cityGigCounts, getEvents } from "../../lib/events";
import GigCalendar from "../GigCalendar";
import GigJsonLd from "../GigJsonLd";

export const metadata: Metadata = {
  title: "Dark Suomi Jyväskylä",
  description: "Alternative music events in Jyväskylä",
};

/** Jyväskylä site: its own venues and data (data/jyvaskyla/events.json). */
export default function JyvaskylaPage() {
  const events = getEvents("jyvaskyla");
  return (
    <>
      <GigJsonLd events={events} city="jyvaskyla" />
      <GigCalendar events={withBandInfo(events, "jyvaskyla")} city="jyvaskyla" cityCounts={cityGigCounts()} />
    </>
  );
}
