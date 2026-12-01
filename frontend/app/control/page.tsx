import type { Metadata } from "next";
import Link from "next/link";
import meta from "../../data/meta.json";
import {
  ACTIONS_URL, JOBS, REPO, feed, festivalBoard, newGigsPerNight, nights, totals, venueBoard,
} from "../../lib/control";
import { lastScraped } from "../../lib/events";
import Ago from "./Ago";
import LiveJobs from "./LiveJobs";
import SystemStatus from "./SystemStatus";
import "./control.css";

export const metadata: Metadata = {
  title: "Control Room – Dark Suomi",
  description: "Scrapers, scheduled jobs and nightly results.",
  // Not linked anywhere, not in the sitemap, not indexed.
  robots: { index: false, follow: false },
};

const QUIET_WARN = 14; // days without a new gig: amber
const QUIET_BAD = 30; //  and red (arenas and festivals can be quiet for long)

function dayLabel(iso: string) {
  const [, m, d] = iso.split("-").map(Number);
  return `${d}.${m}.`;
}

/** The control room: how the scrapers and the scheduled jobs are doing. */
export default function ControlPage() {
  const t = totals();
  const board = venueBoard();
  const fests = festivalBoard();
  const festFailed = fests.filter((f) => f.state === "failed").length;
  const perNight = newGigsPerNight(14);
  const failNights = nights();
  const lastFailed = t.lastNight?.failed ?? [];
  const allVenues = board.flatMap((c) => c.venues);
  const quiet = allVenues.filter((v) => v.daysQuiet >= QUIET_WARN).length;
  const maxNight = Math.max(1, ...perNight.map((n) => n.shown + n.hidden));
  const maxFail = Math.max(1, ...failNights.map((n) => n.failed.length));

  const tiles: [string, string | number, string, string?][] = [
    ["Upcoming gigs", t.upcoming, t.gigs.map((g) => `${g.city} ${g.n}`).join(" · ")],
    ["Venues", t.venues, quiet ? `${quiet} quiet ${QUIET_WARN}+ days` : "all finding gigs", quiet ? "var(--warn)" : undefined],
    ["Failed last night", lastFailed.length, t.lastNight ? dayLabel(t.lastNight.date) : "no report yet", lastFailed.length ? "var(--bad)" : undefined],
    ["New gigs · 7 nights", t.newThisWeek, "found by the scrapers"],
    ["Festivals", t.festivals, festFailed ? `${festFailed} site(s) failed last night` : `${t.festivalActs} acts · checked ${dayLabel(t.festivalsUpdated)}`, festFailed ? "var(--bad)" : undefined],
    ["Stand-up shows", t.standup, "upcoming on /standup"],
    ["Release radar", t.releases, `${t.bands} bands in the directory`],
  ];

  return (
    <main className="control-room">
      <div className="relative z-10 max-w-7xl mx-auto px-4 sm:px-6 py-6 space-y-5">
        {/* Header */}
        <header className="panel px-5 py-4 flex flex-wrap items-center gap-x-8 gap-y-3">
          {/* eslint-disable-next-line @next/next/no-img-element -- small static logo */}
          <img src="/logo.webp" alt="" width={56} height={56} className="rounded" />
          <div>
            <h1 className="text-2xl sm:text-3xl font-black tracking-[0.2em] text-[var(--hi)] glow">DARK SUOMI</h1>
            <p className="text-xs tracking-[0.35em] text-[var(--pink)]">CONTROL ROOM · SCRAPER COMMAND</p>
          </div>
          <div className="ml-auto panel px-4 py-2 text-xs leading-6">
            <div>
              SYSTEM STATUS: <SystemStatus lastScraped={meta.lastScraped} failed={lastFailed.length} />
            </div>
            <div>LAST SCRAPE: {lastScraped} (<Ago iso={meta.lastScraped} />)</div>
            <div>JOBS: {JOBS.length} SCHEDULED · VENUES: {t.venues}</div>
          </div>
        </header>

        {/* Tiles */}
        <section className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-7 gap-3">
          {tiles.map(([label, value, sub, colour]) => (
            <div key={label} className="panel px-4 py-3">
              <div className="text-3xl font-black tabular-nums glow" style={{ color: colour ?? "var(--hi)" }}>{value}</div>
              <div className="text-[11px] tracking-[0.2em] uppercase text-[var(--accent)] mt-1">{label}</div>
              <div className="text-[11px] text-[var(--dim)] mt-0.5 truncate">{sub}</div>
            </div>
          ))}
        </section>

        <div className="grid grid-cols-1 lg:grid-cols-5 gap-5">
          {/* Scheduled jobs */}
          <section className="panel p-4 min-w-0 lg:col-span-3">
            <h2 className="panel-title">
              <span>Scheduled jobs</span>
              <a href={ACTIONS_URL} target="_blank" rel="noopener noreferrer" className="text-[var(--dim)] hover:text-[var(--hi)] tracking-normal normal-case font-normal">
                GitHub Actions ↗
              </a>
            </h2>
            <LiveJobs jobs={JOBS} repo={REPO} />
          </section>

          {/* Last night */}
          <section className="panel p-4 min-w-0 lg:col-span-2">
            <h2 className="panel-title">
              <span>Last night&apos;s report</span>
              <span className="text-[var(--dim)] tracking-normal font-normal">{t.lastNight ? dayLabel(t.lastNight.date) : "—"}</span>
            </h2>
            {!t.lastNight && <p className="text-sm text-[var(--dim)]">The first report comes with the next nightly scrape.</p>}
            {t.lastNight && lastFailed.length === 0 && (
              <p className="text-sm"><span className="lamp lamp-ok mr-2" />Every step ran.</p>
            )}
            <ul className="space-y-2">
              {lastFailed.map((f) => (
                <li key={f.step} className="text-sm">
                  <span className="lamp lamp-bad mr-2" />
                  <span className="text-[var(--hi)] font-bold">{f.step}</span>
                  <p className="text-xs text-[var(--dim)] ml-5 break-words">{f.reason}</p>
                </li>
              ))}
            </ul>
            <h3 className="text-[11px] tracking-[0.2em] uppercase text-[var(--accent)] mt-5 mb-2">Failed steps · 14 nights</h3>
            <div className="flex items-end gap-1 h-16" aria-label="Failed steps per night">
              {failNights.length === 0 && <span className="text-xs text-[var(--dim)]">No history yet.</span>}
              {failNights.map((n) => (
                <div key={n.date} className="flex-1 flex flex-col items-center justify-end h-full" title={`${dayLabel(n.date)}: ${n.failed.length} failed`}>
                  <div className={n.failed.length ? "bar-bad w-full" : "w-full h-[2px] bg-[var(--ok)]"} style={n.failed.length ? { height: `${(n.failed.length / maxFail) * 100}%` } : undefined} />
                </div>
              ))}
            </div>
          </section>
        </div>

        {/* Scraper board */}
        <section className="panel p-4">
          <h2 className="panel-title">
            <span>Scraper board · venues</span>
            <span className="text-[var(--dim)] tracking-normal font-normal normal-case flex gap-3 flex-wrap">
              <span><span className="lamp lamp-ok mr-1" />new gig &lt; {QUIET_WARN} d</span>
              <span><span className="lamp lamp-warn mr-1" />quiet {QUIET_WARN}+ d</span>
              <span><span className="lamp lamp-bad mr-1" />quiet {QUIET_BAD}+ d</span>
            </span>
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-x-6 gap-y-4">
            {board.map((c) => (
              <div key={c.city} className="min-w-0">
                <h3 className="text-sm font-bold tracking-[0.2em] text-[var(--pink)] uppercase mb-1">{c.city}</h3>
                <ul className="text-xs space-y-1">
                  {c.venues.map((v) => {
                    const lamp = v.daysQuiet >= QUIET_BAD ? "lamp-bad" : v.daysQuiet >= QUIET_WARN ? "lamp-warn" : "lamp-ok";
                    return (
                      <li key={v.venue} className="flex items-center gap-2" title={`Last new gig found ${dayLabel(v.lastNew)} (${v.daysQuiet} d ago)`}>
                        <span className={`lamp ${lamp}`} />
                        <span className="truncate flex-1 text-[var(--mid)]">{v.venue}</span>
                        <span className="tabular-nums text-[var(--hi)]">{v.upcoming}</span>
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))}
          </div>
        </section>

        {/* Festival board */}
        <section className="panel p-4">
          <h2 className="panel-title">
            <span>Festival board · /festivals</span>
            <span className="text-[var(--dim)] tracking-normal font-normal normal-case flex gap-3 flex-wrap">
              <span><span className="lamp lamp-ok mr-1" />line-up out</span>
              <span><span className="lamp lamp-warn mr-1" />no acts yet</span>
              <span><span className="lamp lamp-bad mr-1" />site failed last night</span>
              <span><span className="lamp mr-1 opacity-40 lamp-warn" />over</span>
            </span>
          </h2>
          <ul className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-x-6 gap-y-1 text-xs">
            {fests.map((f) => {
              const lamp = f.state === "failed" ? "lamp-bad" : f.state === "ok" ? "lamp-ok" : "lamp-warn";
              return (
                <li key={f.key} className={`flex items-center gap-2 ${f.state === "past" ? "opacity-40" : ""}`}
                  title={`Line-up last changed ${dayLabel(f.lineupChanged)}`}>
                  <span className={`lamp ${lamp}`} />
                  <span className="tabular-nums text-[var(--dim)] w-11 shrink-0">{dayLabel(f.start)}</span>
                  <a href={`/festivals#${f.key}`} className="truncate flex-1 text-[var(--mid)] hover:text-[var(--hi)]">
                    {f.name} <span className="text-[var(--dim)]">· {f.city}</span>
                  </a>
                  <span className="tabular-nums text-[var(--hi)]" title="acts announced">{f.acts}</span>
                </li>
              );
            })}
          </ul>
        </section>

        <div className="grid grid-cols-1 lg:grid-cols-5 gap-5">
          {/* New gigs chart */}
          <section className="panel p-4 min-w-0 lg:col-span-3">
            <h2 className="panel-title">
              <span>New gigs found · 14 nights</span>
              <span className="text-[var(--dim)] tracking-normal font-normal normal-case">
                <span className="inline-block w-2.5 h-2.5 bar mr-1" />shown <span className="inline-block w-2.5 h-2.5 bar-hidden ml-2 mr-1" />hidden genres
              </span>
            </h2>
            <div className="flex items-end gap-1.5 h-40">
              {perNight.map((n) => (
                <div key={n.date} className="flex-1 flex flex-col items-center justify-end h-full" title={`${dayLabel(n.date)}: ${n.shown} shown, ${n.hidden} hidden, ${n.releases} releases`}>
                  <span className="text-[10px] text-[var(--hi)] tabular-nums">{n.shown + n.hidden || ""}</span>
                  <div className="w-full flex flex-col justify-end" style={{ height: `${((n.shown + n.hidden) / maxNight) * 85}%` }}>
                    <div className="bar-hidden w-full" style={{ flexGrow: n.hidden }} />
                    <div className="bar w-full" style={{ flexGrow: n.shown }} />
                  </div>
                  <span className="text-[9px] text-[var(--dim)] mt-1">{dayLabel(n.date)}</span>
                </div>
              ))}
            </div>
          </section>

          {/* Feed */}
          <section className="panel p-4 min-w-0 lg:col-span-2">
            <h2 className="panel-title">
              <span>Recent finds · live feed</span>
              <Link href="/updates" className="text-[var(--dim)] hover:text-[var(--hi)] tracking-normal normal-case font-normal">/updates</Link>
            </h2>
            <ul className="text-xs space-y-1.5">
              {feed().map((f, i) => (
                <li key={i} className="flex gap-2">
                  <span className="text-[var(--dim)] tabular-nums w-11 shrink-0">{dayLabel(f.day)}</span>
                  <span className={f.kind === "release" ? "text-[var(--pink)]" : "text-[var(--hi)]"}>{f.kind === "release" ? "♪ " : ""}{f.text}</span>
                  <span className="text-[var(--dim)] truncate">· {f.where}</span>
                </li>
              ))}
            </ul>
          </section>
        </div>

        {/* Quick actions */}
        <section className="panel p-4">
          <h2 className="panel-title"><span>Quick actions</span></h2>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-9 gap-3">
            {([
              ["Run nightly scrape", `${ACTIONS_URL}/workflows/nightly-scrape.yml`],
              ["Instagram draft", `${ACTIONS_URL}/workflows/instagram-weekly.yml`],
              ["TikTok video", `${ACTIONS_URL}/workflows/tiktok-weekly.yml`],
              ["All run logs", ACTIONS_URL],
              ["Daily updates", "/updates"],
              ["Festivals", "/festivals"],
              ["Release radar", "/releases"],
              ["Stand-up", "/standup"],
              ["Band directory", "/bands"],
            ] as const).map(([label, href]) => (
              <a key={label} href={href} {...(href.startsWith("http") ? { target: "_blank", rel: "noopener noreferrer" } : {})}
                className="panel px-3 py-3 text-center text-xs tracking-[0.15em] uppercase text-[var(--hi)] hover:border-[var(--pink)] hover:text-[var(--pink)] transition-colors">
                {label}
              </a>
            ))}
          </div>
        </section>

        <p className="text-[10px] text-center text-[var(--dim)] tracking-[0.3em]">
          DARK SUOMI CONTROL ROOM · DATA AS OF THE LAST DEPLOY · LIVE JOB STATUS FROM GITHUB
        </p>
      </div>
    </main>
  );
}
