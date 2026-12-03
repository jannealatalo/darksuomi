import type { Metadata } from "next";
import ViceView from "../vice/ViceView";
import "../vice/vice.css";
import "./vault.css";

export const metadata: Metadata = {
  title: "Vault Terminal – Dark Suomi",
  description: "Scrapers, scheduled tasks and nightly results, on a green phosphor screen.",
  // Not linked anywhere, not in the sitemap, not indexed.
  robots: { index: false, follow: false },
};

/** The same control room on a green phosphor terminal. */
export default function VaultControlPage() {
  return <ViceView theme="vault" />;
}
