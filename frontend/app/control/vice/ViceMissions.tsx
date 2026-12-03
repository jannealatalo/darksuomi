"use client";

import { useEffect, useState } from "react";
import type { Job } from "../../../lib/control";
import { ago, fiTime, nextRun, until } from "../LiveJobs";

type Run = {
  id: number;
  path: string;
  status: string;
  conclusion: string | null;
  created_at: string;
  updated_at: string;
  html_url: string;
  event: string;
};

type Theme = "vice" | "vault" | "suomi";

/** Words per skin, with the relative times ("3 h ago", "in 2 h") in that language. */
const WORDS: Record<Theme, {
  ok: string; bad: string; run: string; idle: string;
  okDetail: string; badDetail: string; runDetail: string;
  pc: string; noRun: string; noStatus: string;
  inside: (job: string) => string;
  ago: (iso: string, now: number) => string;
  until: (d: Date, now: number) => string;
}> = {
  vice: {
    ok: "Passed", bad: "Failed", run: "On the move", idle: "Standby",
    okDetail: "Mission passed", badDetail: "Mission failed", runDetail: "Running now",
    pc: "Runs as a task on this PC", noRun: "No run yet", noStatus: "Status unavailable",
    inside: (job) => `Runs inside ${job.toLowerCase()}`,
    ago, until,
  },
  vault: {
    ok: "Complete", bad: "Failed", run: "Working", idle: "Idle",
    okDetail: "Task complete", badDetail: "Task failed", runDetail: "Running now",
    pc: "Runs as a task on this PC", noRun: "No run yet", noStatus: "Status unavailable",
    inside: (job) => `Runs inside ${job.toLowerCase()}`,
    ago, until,
  },
  suomi: {
    ok: "Onnistui", bad: "Epäonnistui", run: "Käynnissä", idle: "Odottaa",
    okDetail: "Onnistui", badDetail: "Epäonnistui", runDetail: "Käynnissä nyt",
    pc: "Ajastettu tehtävä tällä koneella", noRun: "Ei ajoja vielä", noStatus: "Tila ei saatavilla",
    inside: () => "Yöajon osa",
    ago: (iso, now) => `${spanFi(now - Date.parse(iso))} sitten`,
    until: (d, now) => `${spanFi(d.getTime() - now)} päästä`,
  },
};

/** "45 min", "13 h", "3 d" for a span of milliseconds (no sign). */
function spanFi(ms: number): string {
  const min = Math.max(0, Math.round(ms / 60000));
  if (min < 60) return `${min} min`;
  if (min < 48 * 60) return `${Math.floor(min / 60)} h ${min % 60} min`;
  return `${Math.round(min / 1440)} d`;
}

/** The scheduled jobs as missions (or tasks): each one's latest GitHub Actions run and next start. */
export default function ViceMissions({ jobs, repo, theme = "vice" }: { jobs: Job[]; repo: string; theme?: Theme }) {
  const words = WORDS[theme];
  const [runs, setRuns] = useState<Run[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  // Set after the page loads: the page is prerendered, so no clock reads while rendering.
  const [now, setNow] = useState<number | null>(null);

  useEffect(() => {
    let alive = true;
    const first = setTimeout(() => setNow(Date.now()), 0);
    fetch(`https://api.github.com/repos/${repo}/actions/runs?per_page=60`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`GitHub ${r.status}`))))
      .then((d) => alive && setRuns(d.workflow_runs as Run[]))
      .catch((e: Error) => alive && setError(e.message));
    const timer = setInterval(() => setNow(Date.now()), 30_000);
    return () => {
      alive = false;
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [repo]);

  return (
    <div>
      <ul className="vice-missions">
        {jobs.map((job) => {
          const latest = job.workflow
            ? runs?.find((r) => r.path.endsWith(`/${job.workflow}`) && r.status === "completed")
            : undefined;
          const running = job.workflow
            ? runs?.find((r) => r.path.endsWith(`/${job.workflow}`) && r.status !== "completed")
            : undefined;
          // QStash starts it on time; GitHub's own crons are only backups then.
          const next = now === null
            ? null
            : job.qstash
              ? nextRun(job.qstash, new Date(now), true)
              : job.crons.length
                ? job.crons.map((c) => nextRun(c, new Date(now))).sort((a, b) => a.getTime() - b.getTime())[0]
                : null;

          let tone: "ok" | "bad" | "run" | "idle" = "idle";
          let chip: string = words.idle;
          let detail = job.inside
            ? words.inside(job.inside)
            : job.where === "This PC"
              ? words.pc
              : words.noRun;
          if (running) {
            tone = "run";
            chip = words.run;
            detail = words.runDetail;
          } else if (latest) {
            tone = latest.conclusion === "success" ? "ok" : "bad";
            chip = tone === "ok" ? words.ok : words.bad;
            if (now !== null) detail = `${tone === "ok" ? words.okDetail : words.badDetail} · ${words.ago(latest.updated_at, now)}`;
          } else if (job.workflow && error) {
            detail = words.noStatus;
          }
          const link = running?.html_url ?? latest?.html_url;

          return (
            <li key={job.name} className={`vice-mission is-${tone}`}>
              <span className={`vice-lamp is-${tone}`} aria-hidden="true" />
              <div className="vice-mission-head min-w-0">
                <span className="vice-mission-name">{job.name}</span>
                <span className={`vice-chip is-${tone}`}>{chip}</span>
              </div>
              {next && now !== null ? (
                <div className="vice-mission-when">
                  {words.until(next, now)}
                  <small>
                    {fiTime(next)}
                    {job.qstash ? " · QStash" : " · GitHub cron"}
                  </small>
                </div>
              ) : (
                <span />
              )}
              <p className="vice-mission-detail" style={{ gridColumn: "2 / -1" }}>
                {job.what}
                {" · "}
                {link ? (
                  <a href={link} target="_blank" rel="noopener noreferrer">{detail}</a>
                ) : (
                  <span>{detail}</span>
                )}
              </p>
            </li>
          );
        })}
      </ul>
      {error && <p className="vice-error">Live status: {error} (GitHub allows 60 lookups an hour)</p>}
    </div>
  );
}
