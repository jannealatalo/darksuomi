import type { Metadata } from "next";
import Link from "next/link";
import {
  FESTIVALS, FESTIVALS_UPDATED, type Festival, dayLabel, festivalDates, festivalsByMonth, fiDate,
} from "../../lib/festivals";
import SiteFooter from "../SiteFooter";

export const metadata: Metadata = {
  title: "Festivals in Finland – Dark Suomi",
  description:
    "Summer festivals across Finland, from Tuska, Nummirock and Steelfest to Ruisrock, Flow and Kuopiorock: dates, places and the line-ups announced so far, updated every night.",
};

const LINK = "text-purple-400 hover:text-purple-300";

function Lineup({ f }: { f: Festival }) {
  if (f.acts.length === 0) {
    return <p className="text-sm text-gray-500 italic">No acts announced on the festival&apos;s site yet.</p>;
  }
  if (f.byDay) {
    return (
      <dl className="space-y-1.5 text-sm">
        {f.days.map((d) => (
          <div key={d} className="flex gap-3">
            <dt className="w-16 shrink-0 text-gray-500 tabular-nums">{dayLabel(d)}</dt>
            <dd className="text-gray-200">{(f.byDay?.[d] ?? []).join(" · ") || "—"}</dd>
          </div>
        ))}
      </dl>
    );
  }
  return <p className="text-sm text-gray-200 leading-relaxed">{f.acts.join(" · ")}</p>;
}

function FestivalCard({ f }: { f: Festival }) {
  return (
    <li id={f.key} className="scroll-mt-4 rounded-lg border border-gray-800 bg-gray-950 p-4 space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h3 className="text-xl font-bold text-gray-100">{f.name}</h3>
        <span className="text-sm text-purple-300 tabular-nums">{festivalDates(f.days)}</span>
      </div>
      <p className="text-sm text-gray-400">
        {f.city} · {f.place}
        {f.acts.length > 0 && <span className="text-gray-600"> · {f.acts.length} acts so far</span>}
      </p>
      <Lineup f={f} />
      {f.note && <p className="text-xs text-gray-500">{f.note}</p>}
      <p className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
        <a href={f.site} target="_blank" rel="noopener noreferrer" className={LINK}>Festival site ↗</a>
        {f.tickets && f.tickets !== f.site && (
          <a href={f.tickets} target="_blank" rel="noopener noreferrer" className={LINK}>Tickets ↗</a>
        )}
        {f.instagram && (
          <a href={`https://www.instagram.com/${f.instagram}/`} target="_blank" rel="noopener noreferrer" className={LINK}>
            Instagram ↗
          </a>
        )}
        <span className="text-gray-600 text-xs self-center">line-up updated {fiDate(f.lineupChanged)}</span>
      </p>
    </li>
  );
}

/** Festivals across Finland: dates, places and line-ups so far. */
export default function FestivalsPage() {
  const months = festivalsByMonth();
  return (
    <main className="min-h-screen bg-black text-gray-300">
      <div className="max-w-4xl mx-auto px-6 py-10">
        <p className="mb-6 text-sm">
          <Link href="/" className={LINK}>← Upcoming gigs</Link>
          <span className="text-gray-600"> · </span>
          <Link href="/bands" className={LINK}>Band Directory</Link>
        </p>
        <header className="mb-6 space-y-2">
          <h1 className="text-3xl font-bold text-gray-100">Festivals in Finland</h1>
          <p className="text-sm text-gray-400 max-w-2xl">
            {FESTIVALS.length} festivals around Finland, from metal and rock to blues, jazz and pop.
            The line-ups are what each festival has announced on its own site, checked every night
            (last on {fiDate(FESTIVALS_UPDATED)}). Festivals in Helsinki, Tampere, Turku and Oulu are
            in those cities&apos; gig lists too.
          </p>
          <nav className="flex flex-wrap gap-x-3 gap-y-1 text-xs pt-1" aria-label="Festivals">
            {FESTIVALS.map((f) => (
              <a key={f.key} href={`#${f.key}`} className="text-gray-400 hover:text-gray-100">{f.name}</a>
            ))}
          </nav>
        </header>
        {months.map(({ month, festivals }) => (
          <section key={month} className="mb-8">
            <h2 className="text-sm font-bold tracking-widest uppercase text-purple-400 mb-3">{month}</h2>
            <ul className="space-y-4">
              {festivals.map((f) => <FestivalCard key={f.key} f={f} />)}
            </ul>
          </section>
        ))}
        <SiteFooter />
      </div>
    </main>
  );
}
