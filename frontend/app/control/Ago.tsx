"use client";

import { useEffect, useState } from "react";

/** "3 h 12 min ago", kept current while the page is open. */
export default function Ago({ iso, word = "ago" }: { iso: string; word?: string }) {
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => {
    const tick = () => setNow(Date.now());
    const first = setTimeout(tick, 0);
    const timer = setInterval(tick, 30_000);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
    };
  }, []);
  if (now === null) return <span>…</span>;
  const min = Math.max(0, Math.round((now - Date.parse(iso)) / 60000));
  const text = min < 60 ? `${min} min` : `${Math.floor(min / 60)} h ${min % 60} min`;
  return <span>{`${text} ${word}`}</span>;
}
