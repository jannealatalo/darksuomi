import type { Metadata } from "next";
import { withBandInfo } from "../../lib/bands";
import { cityGigCounts, getEvents } from "../../lib/events";
import GigCalendar from "../GigCalendar";
import GigJsonLd from "../GigJsonLd";

export const metadata: Metadata = {
  title: "Dark Suomi Kuopio",
  description: "Alternative music events in Kuopio",
};

/** Kuopio site: its own venues and data (data/kuopio/events.json). */
export default function KuopioPage() {
  const events = getEvents("kuopio");
  return (
    <>
      <GigJsonLd events={events} city="kuopio" />
      <GigCalendar events={withBandInfo(events, "kuopio")} city="kuopio" cityCounts={cityGigCounts()} />
    </>
  );
}
