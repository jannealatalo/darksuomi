"use client";

import { useEffect, useState } from "react";

/** ONLINE / DEGRADED (steps failed last night) / STALE (no scrape in 30 h). */
export default function SystemStatus({ lastScraped, failed }: { lastScraped: string; failed: number }) {
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => {
    const tick = () => setNow(Date.now());
    const first = setTimeout(tick, 0);
    const timer = setInterval(tick, 60_000);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
    };
  }, []);
  if (now === null) return <span className="font-bold">…</span>;
  const stale = (now - Date.parse(lastScraped)) / 3_600_000 > 30;
  const status = stale ? "STALE" : failed ? "DEGRADED" : "ONLINE";
  const colour = status === "ONLINE" ? "var(--ok)" : status === "DEGRADED" ? "var(--warn)" : "var(--bad)";
  return <span className="font-bold" style={{ color: colour }}>{status}</span>;
}
