import type { Metadata } from "next";
import ViceView from "./ViceView";
import "./vice.css";

export const metadata: Metadata = {
  title: "Mission Control – Dark Suomi",
  description: "Scrapers, scheduled jobs and nightly results, in a neon mood.",
  // Not linked anywhere, not in the sitemap, not indexed.
  robots: { index: false, follow: false },
};

/** The control room in a neon sunset. */
export default function ViceControlPage() {
  return <ViceView />;
}
