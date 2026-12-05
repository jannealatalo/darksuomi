import type { Metadata } from "next";
import { withBandInfo } from "../../lib/bands";
import { cityGigCounts, getEvents } from "../../lib/events";
import GigCalendar from "../GigCalendar";
import GigJsonLd from "../GigJsonLd";

export const metadata: Metadata = {
  title: "Dark Suomi Lahti",
  description: "Alternative music events in Lahti",
};

/** Lahti site: its own venues and data (data/lahti/events.json). */
export default function LahtiPage() {
  const events = getEvents("lahti");
  return (
    <>
      <GigJsonLd events={events} city="lahti" />
      <GigCalendar events={withBandInfo(events, "lahti")} city="lahti" cityCounts={cityGigCounts()} />
    </>
  );
}
