import meta from "../../../data/meta.json";
import Link from "next/link";
import {
  JOBS, REPO, feed, festivalBoard, newGigsPerNight, nights, totals, venueBoard,
} from "../../../lib/control";
import { lastScraped } from "../../../lib/events";
import Ago from "../Ago";
import SystemStatus from "../SystemStatus";
import ViceMissions from "./ViceMissions";

const QUIET_WARN = 14; // days without a new gig: amber
const QUIET_BAD = 30; //  and red (arenas and festivals can be quiet for long)

export type Theme = "vice" | "vault" | "suomi";

/** Every label that differs between the skins; the layout and the data are shared. */
type Copy = {
  sub: string;
  system: string;
  lastScrape: string;
  ago: string;
  wanted: string;
  star: string;
  pill: string;
  missions: string;
  districts: string;
  events: string;
  finds: string;
  lastNight: string;
  tiles: { upcoming: string; venues: string; failed: string; newGigs: string; festivals: string; standup: string; releases: string };
  notes: {
    quiet: (n: number, days: number) => string;
    allFinding: string;
    noReport: string;
    foundByScrapers: string;
    festFailed: (n: number) => string;
    festActs: (acts: number, date: string) => string;
    standup: string;
    bands: (n: number) => string;
  };
  firstReport: string;
  clean: string;
  failedSteps: string;
  noHistory: string;
  legend: { ok: (d: number) => string; warn: (d: number) => string; bad: (d: number) => string; festivals: string; shown: string; hidden: string; findsHint: string };
  ticker: { gig: string; release: string; empty: string };
  actsTitle: string;
  footer: string;
  back: string;
  backHref: string;
};

const COPY: Record<Theme, Copy> = {
  vice: {
    sub: "Mission control · scraper operations",
    system: "System",
    lastScrape: "Last scrape",
    ago: "ago",
    wanted: "Wanted level",
    star: "★",
    pill: "Missions",
    missions: "Scheduled missions",
    districts: "Districts · venues",
    events: "Events · festivals",
    finds: "New finds · 14 nights",
    lastNight: "Last night's report",
    tiles: {
      upcoming: "Upcoming gigs", venues: "Venues", failed: "Failed last night", newGigs: "New gigs · 7 nights",
      festivals: "Festivals", standup: "Stand-up shows", releases: "Release radar",
    },
    notes: {
      quiet: (n, days) => `${n} quiet ${days}+ days`,
      allFinding: "all finding gigs",
      noReport: "no report yet",
      foundByScrapers: "found by the scrapers",
      festFailed: (n) => `${n} site(s) failed last night`,
      festActs: (acts, date) => `${acts} acts · checked ${date}`,
      standup: "upcoming on /standup",
      bands: (n) => `${n} bands in the directory`,
    },
    firstReport: "The first report comes with the next nightly scrape.",
    clean: "Every step ran. Clean getaway.",
    failedSteps: "Failed steps · 14 nights",
    noHistory: "No history yet.",
    legend: {
      ok: (d) => `new gig under ${d} days`,
      warn: (d) => `quiet ${d}+`,
      bad: (d) => `quiet ${d}+`,
      festivals: "line-up out · no acts yet · site failed last night · over",
      shown: "shown",
      hidden: "hidden genres",
      findsHint: "shown and hidden by genre",
    },
    ticker: { gig: "Gig", release: "Release", empty: "No new finds yet" },
    actsTitle: "acts announced",
    footer: "Dark Suomi mission control · data as of the last deploy · live mission status from GitHub",
    back: "← Classic control room",
    backHref: "/control",
  },
  vault: {
    sub: "Vault 000 · scraper terminal",
    system: "System",
    lastScrape: "Last scrape",
    ago: "ago",
    wanted: "Threat level",
    star: "☢",
    pill: "Tasks",
    missions: "Scheduled tasks",
    districts: "Sectors · venues",
    events: "Events · festivals",
    finds: "New finds · 14 nights",
    lastNight: "Last night's report",
    tiles: {
      upcoming: "Upcoming gigs", venues: "Venues", failed: "Failed last night", newGigs: "New gigs · 7 nights",
      festivals: "Festivals", standup: "Stand-up shows", releases: "Release radar",
    },
    notes: {
      quiet: (n, days) => `${n} quiet ${days}+ days`,
      allFinding: "all finding gigs",
      noReport: "no report yet",
      foundByScrapers: "found by the scrapers",
      festFailed: (n) => `${n} site(s) failed last night`,
      festActs: (acts, date) => `${acts} acts · checked ${date}`,
      standup: "upcoming on /standup",
      bands: (n) => `${n} bands in the directory`,
    },
    firstReport: "The first report comes with the next nightly scrape.",
    clean: "All tasks clear. Vault is quiet.",
    failedSteps: "Failed steps · 14 nights",
    noHistory: "No history yet.",
    legend: {
      ok: (d) => `new gig under ${d} days`,
      warn: (d) => `quiet ${d}+`,
      bad: (d) => `quiet ${d}+`,
      festivals: "line-up out · no acts yet · site failed last night · over",
      shown: "shown",
      hidden: "hidden genres",
      findsHint: "shown and hidden by genre",
    },
    ticker: { gig: "Gig", release: "Release", empty: "No new finds yet" },
    actsTitle: "acts announced",
    footer: "Dark Suomi terminal · data as of the last deploy · live task status from GitHub",
    back: "← Mission control",
    backHref: "/control/vice",
  },
  suomi: {
    sub: "Ohjauskeskus · keikkojen keruu",
    system: "Järjestelmä",
    lastScrape: "Viimeisin keruu",
    ago: "sitten",
    wanted: "Sisu-taso",
    star: "✚",
    pill: "Tehtävät",
    missions: "Ajastetut tehtävät",
    districts: "Alueet · paikat",
    events: "Tapahtumat · festivaalit",
    finds: "Uudet löydöt · 14 yötä",
    lastNight: "Viime yön raportti",
    tiles: {
      upcoming: "Keikkoja tulossa", venues: "Paikkoja", failed: "Epäonnistui eilen", newGigs: "Uusia keikkoja · 7 yötä",
      festivals: "Festivaaleja", standup: "Stand-up -esityksiä", releases: "Julkaisuradar",
    },
    notes: {
      quiet: (n, days) => `${n} hiljaista yli ${days} päivää`,
      allFinding: "kaikki löytävät keikkoja",
      noReport: "ei raporttia vielä",
      foundByScrapers: "keräilijöiden löytämiä",
      festFailed: (n) => `${n} sivustoa epäonnistui eilen`,
      festActs: (acts, date) => `${acts} esiintyjää · tarkistettu ${date}`,
      standup: "tulossa /standup-sivulla",
      bands: (n) => `${n} bändiä hakemistossa`,
    },
    firstReport: "Ensimmäinen raportti tulee seuraavan yöajon jälkeen.",
    clean: "Kaikki vaiheet onnistuivat. Sisua riittää.",
    failedSteps: "Epäonnistuneet vaiheet · 14 yötä",
    noHistory: "Ei historiaa vielä.",
    legend: {
      ok: (d) => `uusi keikka alle ${d} päivässä`,
      warn: (d) => `hiljainen ${d}+`,
      bad: (d) => `hiljainen ${d}+`,
      festivals: "kokoonpano valmis · ei esiintyjiä vielä · sivu epäonnistui eilen · ohi",
      shown: "näkyvissä",
      hidden: "piilotetut genret",
      findsHint: "näkyvissä ja piilotetut genret",
    },
    ticker: { gig: "Keikka", release: "Julkaisu", empty: "Ei uusia löytöjä vielä" },
    actsTitle: "ilmoitettuja esiintyjiä",
    footer: "Dark Suomi ohjauskeskus · data viimeisimmästä julkaisusta · tehtävien tila GitHubista",
    back: "← Perinteinen ohjauskeskus",
    backHref: "/control",
  },
};

function dayLabel(iso: string) {
  const [, m, d] = iso.split("-").map(Number);
  return `${d}.${m}.`;
}

/** The control room's numbers and boards, in one of its skins (see vice.css, vault.css, suomi.css). */
export default function ViceView({ theme = "vice" }: { theme?: Theme }) {
  const copy = COPY[theme];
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
  // One mark per failed step last night, five at most.
  const wanted = Math.min(5, lastFailed.length);

  const tiles: { label: string; value: number; note: string; bad?: boolean }[] = [
    { label: copy.tiles.upcoming, value: t.upcoming, note: t.gigs.map((g) => `${g.city} ${g.n}`).join(" · ") },
    { label: copy.tiles.venues, value: t.venues, note: quiet ? copy.notes.quiet(quiet, QUIET_WARN) : copy.notes.allFinding },
    {
      label: copy.tiles.failed, value: lastFailed.length, bad: lastFailed.length > 0,
      note: t.lastNight ? dayLabel(t.lastNight.date) : copy.notes.noReport,
    },
    { label: copy.tiles.newGigs, value: t.newThisWeek, note: copy.notes.foundByScrapers },
    {
      label: copy.tiles.festivals, value: t.festivals, bad: festFailed > 0,
      note: festFailed ? copy.notes.festFailed(festFailed) : copy.notes.festActs(t.festivalActs, dayLabel(t.festivalsUpdated)),
    },
    { label: copy.tiles.standup, value: t.standup, note: copy.notes.standup },
    { label: copy.tiles.releases, value: t.releases, note: copy.notes.bands(t.bands) },
  ];

  const themeClass = theme === "vice" ? "" : ` theme-${theme}`;
  // The scrape time reads "03.12.2026 at 08:44" in English; in Finnish it is "klo".
  const scrapedText = theme === "suomi" ? lastScraped.replace(" at ", " klo ") : lastScraped;

  return (
    <main className={`vice-room${themeClass}`}>
      <div className="vice-wrap">
        <header className="vice-hero">
          <div>
            <p className="vice-sub">{copy.sub}</p>
            <h1 className="vice-title">Dark Suomi</h1>
          </div>
          <div className="vice-status">
            <span className="vice-pill">{copy.system} <SystemStatus lastScraped={meta.lastScraped} failed={lastFailed.length} /></span>
            <span className="vice-pill">{copy.lastScrape} {scrapedText} · <Ago iso={meta.lastScraped} word={copy.ago} /></span>
            <span className="vice-pill">
              {copy.wanted}{" "}
              <span className="vice-stars" aria-label={`${wanted} of 5`}>
                {Array.from({ length: 5 }, (_, i) => (
                  <span key={i} className={i < wanted ? "vice-star" : "vice-star is-off"}>{copy.star}</span>
                ))}
              </span>
            </span>
            <span className="vice-pill">{copy.pill} · {JOBS.length}</span>
          </div>
        </header>

        {/* Latest finds, scrolling */}
        <div className="vice-ticker" aria-label="Latest finds">
          <div className="vice-ticker-track">
            {[0, 1].map((copyIndex) => (
              <div key={copyIndex} className="vice-ticker-group" aria-hidden={copyIndex === 1}>
                {news.length === 0 && <span>{copy.ticker.empty}</span>}
                {news.map((n, i) => (
                  <span key={`${copyIndex}-${i}`}>
                    {n.kind === "gig" ? copy.ticker.gig : copy.ticker.release} · {n.text} · {n.where}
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
              <span>{copy.missions}</span>
              <span className="vice-hint">
                <a href={`https://github.com/${REPO}/actions`} target="_blank" rel="noopener noreferrer">GitHub Actions ↗</a>
              </span>
            </h2>
            <ViceMissions jobs={JOBS} repo={REPO} theme={theme} />
          </section>

          {/* Last night */}
          <section className="vice-section">
            <h2 className="vice-section-title">
              <span>{copy.lastNight}</span>
              <span className="vice-hint">{t.lastNight ? dayLabel(t.lastNight.date) : "—"}</span>
            </h2>
            {!t.lastNight && <p className="vice-note">{copy.firstReport}</p>}
            {t.lastNight && lastFailed.length === 0 && <p className="vice-clear">{copy.clean}</p>}
            {lastFailed.map((f) => (
              <div key={f.step} className="vice-fail">
                <span className="vice-lamp is-bad" aria-hidden="true" />
                <div className="min-w-0">
                  <div className="vice-fail-step">{f.step}</div>
                  <p className="vice-fail-reason">{f.reason}</p>
                </div>
              </div>
            ))}

            <h3 className="vice-subhead">{copy.failedSteps}</h3>
            <div className="vice-bars-scroll">
              <div className="vice-chart" style={{ height: "4.5rem" }} aria-label={copy.failedSteps}>
                <div className="vice-bars">
                  {failNights.length === 0 && <span className="vice-note">{copy.noHistory}</span>}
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
            <span>{copy.districts}</span>
            <span className="vice-hint">
              <span className="vice-lamp is-ok" style={{ display: "inline-block", verticalAlign: "middle", marginRight: 6 }} />
              {copy.legend.ok(QUIET_WARN)} ·{" "}
              <span className="vice-lamp is-warn" style={{ display: "inline-block", verticalAlign: "middle", margin: "0 6px" }} />
              {copy.legend.warn(QUIET_WARN)} ·{" "}
              <span className="vice-lamp is-bad" style={{ display: "inline-block", verticalAlign: "middle", margin: "0 6px" }} />
              {copy.legend.bad(QUIET_BAD)}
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
            <span>{copy.events}</span>
            <span className="vice-hint">{copy.legend.festivals}</span>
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
                  <span className="vice-fest-acts" title={copy.actsTitle}>{f.acts}</span>
                </li>
              );
            })}
          </ul>
        </section>

        {/* New finds chart */}
        <section className="vice-section">
          <h2 className="vice-section-title">
            <span>{copy.finds}</span>
            <span className="vice-hint">{copy.legend.findsHint}</span>
          </h2>
          <div className="vice-legend" aria-hidden="true">
            <span><i className="vice-swatch is-shown" />{copy.legend.shown}</span>
            <span><i className="vice-swatch is-hidden" />{copy.legend.hidden}</span>
          </div>
          <div className="vice-bars-scroll">
            <div className="vice-chart" aria-label={copy.finds}>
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
          <p style={{ margin: 0 }}>{copy.footer}</p>
          <Link href={copy.backHref} className="vice-back">{copy.back}</Link>
        </footer>
      </div>
    </main>
  );
}
