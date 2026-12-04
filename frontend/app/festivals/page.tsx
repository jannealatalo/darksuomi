import type { Metadata } from "next";
import Link from "next/link";
import {
  FESTIVALS, FESTIVALS_UPDATED, PAST_FESTIVALS, type Festival, dayLabel, festivalDates,
  festivalsByMonth, fiDate,
} from "../../lib/festivals";
import { CONTACT_EMAIL, DISCORD_INVITE, FACEBOOK_URL, INSTAGRAM_URL } from "../../lib/site";
import SiteFooter from "../SiteFooter";
import FestivalPunchline from "./FestivalPunchline";
import "./festivals.css";

export const metadata: Metadata = {
  title: "Festivals in Finland – Dark Suomi",
  description:
    "Summer festivals across Finland, from Tuska, Nummirock and Steelfest to Ruisrock, Flow and Kuopiorock: dates, places and the line-ups announced so far, updated every night.",
};

const LINK = "text-pink-300 hover:text-amber-200";
/** The jump links at the top: every festival, alphabetically. */
const BY_NAME = [...FESTIVALS].sort((a, b) => a.name.localeCompare(b.name, "fi"));
// One summer colour per month, for the card edges and month headings.
const MONTH_COLOURS = ["#fbbf24", "#f472b6", "#22d3ee", "#a3e635", "#fb923c", "#c084fc"];

function Lineup({ f }: { f: Festival }) {
  if (f.acts.length === 0) {
    return <p className="text-sm text-gray-400 italic">Line-up still under wraps – keep an eye on their Instagram!</p>;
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
    <li id={f.key} className={`fest-card scroll-mt-4 rounded-xl p-4 space-y-3${f.past ? " fest-past" : ""}`}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h3 className="text-xl font-bold text-gray-100">{f.name}</h3>
        <span className="fest-colour text-sm font-semibold tabular-nums">{festivalDates(f.days)}</span>
      </div>
      <p className="text-sm text-gray-400">
        {f.city} · {f.place}
        {f.acts.length > 0 && (
          <span className="text-gray-600"> · {f.acts.length} {f.past ? "acts" : "acts so far"}</span>
        )}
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
        {f.facebook && (
          <a href={f.facebook} target="_blank" rel="noopener noreferrer" className={LINK}>
            Facebook ↗
          </a>
        )}
        {!f.past && (
          <span className="text-gray-600 text-xs self-center">line-up updated {fiDate(f.lineupChanged)}</span>
        )}
      </p>
    </li>
  );
}

/** Festivals across Finland: dates, places and line-ups so far. */
export default function FestivalsPage() {
  const months = festivalsByMonth();
  return (
    <main className="festival-page text-gray-300">
      <div className="max-w-4xl mx-auto px-4 sm:px-6 py-10">
        <p className="mb-6 text-sm">
          <Link href="/" className={LINK}>← Upcoming gigs</Link>
          <span className="text-gray-500"> · </span>
          <Link href="/bands" className={LINK}>Band Directory</Link>
        </p>
        <header className="mb-8 flex flex-col sm:flex-row sm:items-center gap-6">
          <div className="fest-logo self-center sm:self-auto">
            {/* eslint-disable-next-line @next/next/no-img-element -- small static logo */}
            <img src="/logo.webp" alt="Dark Suomi" width={160} height={160} />
            <span className="fest-splash" aria-hidden="true">Festivals</span>
          </div>
          <div className="space-y-2 min-w-0">
            <h1 className="text-3xl sm:text-4xl font-black text-white">
              Finland Festivals 2027 <span aria-hidden="true">☀️🤘</span>
            </h1>
            <FestivalPunchline />
            <p className="text-sm text-gray-200 max-w-2xl">
              {FESTIVALS.length} festivals around Finland, from metal and rock to blues, jazz and
              pop – pick yours and start counting the days. Line-ups are what each festival has
              announced on its own site, checked every night (last on {fiDate(FESTIVALS_UPDATED)}).
              Festivals in Helsinki, Tampere, Turku and Oulu are in those cities&apos; gig lists too.
            </p>
            <p className="text-sm text-amber-200">
              Missing a festival? Send us a note via{" "}
              <a href={DISCORD_INVITE} target="_blank" rel="noopener noreferrer" className={LINK}>Discord</a>,{" "}
              <a href={INSTAGRAM_URL} target="_blank" rel="noopener noreferrer" className={LINK}>Instagram</a>,{" "}
              <a href={FACEBOOK_URL} target="_blank" rel="noopener noreferrer" className={LINK}>Facebook</a> or{" "}
              <a href={`mailto:${CONTACT_EMAIL}`} className={LINK}>email</a>.
            </p>
          </div>
        </header>
        <nav className="flex flex-wrap gap-2 text-xs mb-8" aria-label="Festivals">
          {BY_NAME.map((f) => (
            <a key={f.key} href={`#${f.key}`} className="fest-chip text-gray-200">{f.name}</a>
          ))}
        </nav>
        {months.map(({ month, festivals }, i) => (
          <section key={month} className="mb-10" style={{ "--fest-colour": MONTH_COLOURS[i % MONTH_COLOURS.length] } as React.CSSProperties}>
            <h2 className="fest-colour text-sm font-black tracking-[0.25em] uppercase mb-3">{month}</h2>
            <ul className="space-y-4">
              {festivals.map((f) => <FestivalCard key={f.key} f={f} />)}
            </ul>
          </section>
        ))}
        {PAST_FESTIVALS.length > 0 && (
          <details className="mb-10" style={{ "--fest-colour": "#9ca3af" } as React.CSSProperties}>
            <summary className="cursor-pointer text-sm font-black tracking-[0.25em] uppercase text-gray-400 hover:text-gray-200 mb-3">
              Already happened ({PAST_FESTIVALS.length})
            </summary>
            <p className="text-sm text-gray-400 mb-4">
              Who played, until each festival announces its next edition. Setlists from the
              Helsinki, Tampere, Turku and Oulu ones are under{" "}
              <Link href="/past" className={LINK}>Past gigs &amp; setlists</Link>.
            </p>
            <ul className="space-y-4">
              {PAST_FESTIVALS.map((f) => <FestivalCard key={f.key} f={f} />)}
            </ul>
          </details>
        )}
        <SiteFooter />
      </div>
    </main>
  );
}
