import type { Metadata } from "next";
import ViceView from "../vice/ViceView";
import "../vice/vice.css";
import "./suomi.css";

export const metadata: Metadata = {
  title: "Ohjauskeskus – Dark Suomi",
  description: "Keräilyt, ajastetut tehtävät ja yöajon tulokset, suomalaisittain.",
  // Not linked anywhere, not in the sitemap, not indexed.
  robots: { index: false, follow: false },
};

/** The same control room in a Finnish mood: flag blue, birch bark, pine forest. */
export default function SuomiControlPage() {
  return <ViceView theme="suomi" />;
}
