import type { Metadata } from "next";
import Link from "next/link";
import meta from "../../../data/meta.json";
import {
  JOBS, REPO, feed, festivalBoard, newGigsPerNight, nights, totals, venueBoard,
} from "../../../lib/control";
import { lastScraped } from "../../../lib/events";
import Ago from "../Ago";
import SystemStatus from "../SystemStatus";
import ViceMissions from "./ViceMissions";
import "./vice.css";

export const metadata: Metadata = {
  title: "Mission Control – Dark Suomi",
  description: "Scrapers, scheduled jobs and nightly results, in a neon mood.",
  // Not linked anywhere, not in the sitemap, not indexed.
  robots: { index: false, follow: false },
};

const QUIET_WARN = 14; // days without a new gig: amber
const QUIET_BAD = 30; //  and red (arenas and festivals can be quiet for long)

function dayLabel(iso: string) {
  const [, m, d] = iso.split("-").map(Number);
  return `${d}.${m}.`;
}

/** The control room in a neon sunset: the same numbers, a louder look. */
export default function ViceControlPage() {
  const t = totals();
  const board = venueBoard();
  const fests = festivalBoard();
  const festFailed = fests.filter((f) => f.state === "failed").length;
  const perNight = newGigsPerNight(14);
  const failNights = nights();
  const lastFailed = t.lastNight?.failed ?? [];
  const news = feed(12);
  const allVenues = board.flatMap((c) => c.venues);
  const quiet = allVenues.filter((v) => v.daysQuiet >= QUIET_WARN).length;
  const maxNight = Math.max(1, ...perNight.map((n) => n.shown + n.hidden));
  const maxFail = Math.max(1, ...failNights.map((n) => n.failed.length));
  // "Wanted level": one star per failed step last night, five at most.
  const wanted = Math.min(5, lastFailed.length);

  const tiles: { label: string; value: number; note: string; bad?: boolean }[] = [
    { label: "Upcoming gigs", value: t.upcoming, note: t.gigs.map((g) => `${g.city} ${g.n}`).join(" · ") },
    { label: "Venues", value: t.venues, note: quiet ? `${quiet} quiet ${QUIET_WARN}+ days` : "all finding gigs" },
    {
      label: "Failed last night", value: lastFailed.length, bad: lastFailed.length > 0,
      note: t.lastNight ? dayLabel(t.lastNight.date) : "no report yet",
    },
    { label: "New gigs · 7 nights", value: t.newThisWeek, note: "found by the scrapers" },
    {
      label: "Festivals", value: t.festivals, bad: festFailed > 0,
      note: festFailed ? `${festFailed} site(s) failed last night` : `${t.festivalActs} acts · checked ${dayLabel(t.festivalsUpdated)}`,
    },
    { label: "Stand-up shows", value: t.standup, note: "upcoming on /standup" },
    { label: "Release radar", value: t.releases, note: `${t.bands} bands in the directory` },
  ];

  return (
    <main className="vice-room">
      <div className="vice-wrap">
        <header className="vice-hero">
          <div>
            <p className="vice-sub">Mission control · scraper operations</p>
            <h1 className="vice-title">Dark Suomi</h1>
          </div>
          <div className="vice-status">
            <span className="vice-pill">System <SystemStatus lastScraped={meta.lastScraped} failed={lastFailed.length} /></span>
            <span className="vice-pill">Last scrape {lastScraped} · <Ago iso={meta.lastScraped} /></span>
            <span className="vice-pill">
              Wanted level{" "}
              <span className="vice-stars" aria-label={`${wanted} of 5`}>
                {Array.from({ length: 5 }, (_, i) => (
                  <span key={i} className={i < wanted ? "vice-star" : "vice-star is-off"}>★</span>
                ))}
              </span>
            </span>
            <span className="vice-pill">Missions · {JOBS.length}</span>
          </div>
        </header>

        {/* Latest finds, scrolling */}
        <div className="vice-ticker" aria-label="Latest finds">
          <div className="vice-ticker-track">
            {[0, 1].map((copy) => (
              <div key={copy} className="vice-ticker-group" aria-hidden={copy === 1}>
                {news.length === 0 && <span>No new finds yet</span>}
                {news.map((n, i) => (
                  <span key={`${copy}-${i}`}>
                    {n.kind === "gig" ? "Gig" : "Release"} · {n.text} · {n.where}
                  </span>
                ))}
              </div>
            ))}
          </div>
        </div>

        {/* Stat tiles */}
        <section className="vice-tiles">
          {tiles.map((tile) => (
            <article key={tile.label} className={`vice-card${tile.bad ? " is-bad" : ""}`}>
              <div className="vice-num">{tile.value}</div>
              <div className="vice-label">{tile.label}</div>
              <p className="vice-note">{tile.note}</p>
            </article>
          ))}
        </section>

        <div className="vice-cols">
          {/* Missions */}
          <section className="vice-section">
            <h2 className="vice-section-title">
              <span>Scheduled missions</span>
              <span className="vice-hint">
                <a href={`https://github.com/${REPO}/actions`} target="_blank" rel="noopener noreferrer">GitHub Actions ↗</a>
              </span>
            </h2>
            <ViceMissions jobs={JOBS} repo={REPO} />
          </section>

          {/* Last night */}
          <section className="vice-section">
            <h2 className="vice-section-title">
              <span>Last night&apos;s report</span>
              <span className="vice-hint">{t.lastNight ? dayLabel(t.lastNight.date) : "—"}</span>
            </h2>
            {!t.lastNight && <p className="vice-note">The first report comes with the next nightly scrape.</p>}
            {t.lastNight && lastFailed.length === 0 && <p className="vice-clear">Every step ran. Clean getaway.</p>}
            {lastFailed.map((f) => (
              <div key={f.step} className="vice-fail">
                <span className="vice-lamp is-bad" aria-hidden="true" />
                <div className="min-w-0">
                  <div className="vice-fail-step">{f.step}</div>
                  <p className="vice-fail-reason">{f.reason}</p>
                </div>
              </div>
            ))}

            <h3 className="vice-subhead">Failed steps · 14 nights</h3>
            <div className="vice-bars-scroll">
              <div className="vice-chart" style={{ height: "4.5rem" }} aria-label="Failed steps per night">
                <div className="vice-bars">
                  {failNights.length === 0 && <span className="vice-note">No history yet.</span>}
                  {failNights.map((n) => (
                    <div key={n.date} className="vice-bar-col" title={`${dayLabel(n.date)}: ${n.failed.length} failed`}>
                      <div className="vice-bar-stack" style={{ height: n.failed.length ? `${(n.failed.length / maxFail) * 100}%` : undefined }}>
                        {n.failed.length ? <div className="vice-bar-fail" style={{ height: "100%" }} /> : <div className="vice-bar-quiet" />}
                      </div>
                      <span className="vice-bar-day">{dayLabel(n.date)}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </section>
        </div>

        {/* Districts: the venue board */}
        <section className="vice-section">
          <h2 className="vice-section-title">
            <span>Districts · venues</span>
            <span className="vice-hint">
              <span className="vice-lamp is-ok" style={{ display: "inline-block", verticalAlign: "middle", marginRight: 6 }} />
              new gig under {QUIET_WARN} days ·{" "}
              <span className="vice-lamp is-warn" style={{ display: "inline-block", verticalAlign: "middle", margin: "0 6px" }} />
              quiet {QUIET_WARN}+ ·{" "}
              <span className="vice-lamp is-bad" style={{ display: "inline-block", verticalAlign: "middle", margin: "0 6px" }} />
              quiet {QUIET_BAD}+
            </span>
          </h2>
          <div className="vice-districts">
            {board.map((c) => (
              <div key={c.city} className="min-w-0">
                <h3 className="vice-district-name">{c.city}</h3>
                {c.venues.map((v) => {
                  const tone = v.daysQuiet >= QUIET_BAD ? "bad" : v.daysQuiet >= QUIET_WARN ? "warn" : "ok";
                  return (
                    <div key={v.venue} className="vice-venue" title={`Last new gig found ${dayLabel(v.lastNew)} (${v.daysQuiet} d ago)`}>
                      <span className={`vice-lamp is-${tone}`} aria-hidden="true" />
                      <span className="vice-venue-name">{v.venue}</span>
                      <span className="vice-venue-count">{v.upcoming}</span>
                    </div>
                  );
                })}
              </div>
            ))}
          </div>
        </section>

        {/* Events: the festival board */}
        <section className="vice-section">
          <h2 className="vice-section-title">
            <span>Events · festivals</span>
            <span className="vice-hint">
              line-up out · no acts yet · site failed last night · over
            </span>
          </h2>
          <ul className="vice-fests">
            {fests.map((f) => {
              const tone = f.state === "failed" ? "bad" : f.state === "ok" ? "ok" : "warn";
              return (
                <li key={f.key} className={`vice-fest${f.state === "past" ? " is-past" : ""}`} title={`Line-up last changed ${dayLabel(f.lineupChanged)}`}>
                  <span className={`vice-lamp is-${tone}`} aria-hidden="true" />
                  <span className="vice-fest-date">{dayLabel(f.start)}</span>
                  <a href={`/festivals#${f.key}`} className="vice-fest-link">
                    {f.name} <span>· {f.city}</span>
                  </a>
                  <span className="vice-fest-acts" title="acts announced">{f.acts}</span>
                </li>
              );
            })}
          </ul>
        </section>

        {/* New finds chart */}
        <section className="vice-section">
          <h2 className="vice-section-title">
            <span>New finds · 14 nights</span>
            <span className="vice-hint">shown and hidden by genre</span>
          </h2>
          <div className="vice-legend" aria-hidden="true">
            <span><i className="vice-swatch" style={{ background: "linear-gradient(180deg, var(--yellow), var(--pink))" }} />shown</span>
            <span><i className="vice-swatch" style={{ background: "rgba(131, 56, 236, 0.7)" }} />hidden genres</span>
          </div>
          <div className="vice-bars-scroll">
            <div className="vice-chart" aria-label="New gigs found per night">
              <div className="vice-bars">
                {perNight.map((n) => (
                  <div
                    key={n.date}
                    className="vice-bar-col"
                    title={`${dayLabel(n.date)}: ${n.shown} shown, ${n.hidden} hidden, ${n.releases} releases`}
                  >
                    <span className="vice-bar-count">{n.shown + n.hidden || ""}</span>
                    <div className="vice-bar-stack" style={{ height: `${((n.shown + n.hidden) / maxNight) * 80}%` }}>
                      <div className="vice-bar-hidden" style={{ flexGrow: n.hidden }} />
                      <div className="vice-bar-shown" style={{ flexGrow: n.shown }} />
                    </div>
                    <span className="vice-bar-day">{dayLabel(n.date)}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </section>

        <footer className="vice-footer">
          <p style={{ margin: 0 }}>Dark Suomi mission control · data as of the last deploy · live mission status from GitHub</p>
          <Link href="/control" className="vice-back">← Classic control room</Link>
        </footer>
      </div>
    </main>
  );
}
