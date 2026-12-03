"use client";

import { useEffect, useState } from "react";
import type { Job } from "../../lib/control";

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

/** Helsinki wall-clock time of `d`, written as if it were UTC (for date maths). */
const helsinkiWall = (d: Date) =>
  Date.parse(d.toLocaleString("sv-SE", { timeZone: "Europe/Helsinki" }).replace(" ", "T") + "Z");

/**
 * Next time a simple cron ("m h * * dow" or "m h * * *") fires after `now`:
 * UTC for GitHub's crons, Helsinki time (summer time included) for QStash's.
 */
export function nextRun(cron: string, now: Date, helsinki = false): Date {
  const [m, h, , , dow] = cron.split(" ");
  const today = new Date(helsinki ? helsinkiWall(now) : now.getTime());
  for (let add = 0; add < 8; add++) {
    const wall = Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate() + add, +h, +m);
    // Helsinki: shift by the UTC offset in force at that time.
    const d = new Date(helsinki ? wall - (helsinkiWall(new Date(wall)) - wall) : wall);
    if (d > now && (dow === "*" || +dow === new Date(wall).getUTCDay())) return d;
  }
  return now;
}

export function ago(iso: string, now: number): string {
  const min = Math.round((now - Date.parse(iso)) / 60000);
  if (min < 60) return `${min} min ago`;
  if (min < 48 * 60) return `${Math.round(min / 60)} h ago`;
  return `${Math.round(min / 1440)} d ago`;
}

export function until(d: Date, now: number): string {
  const min = Math.max(0, Math.round((d.getTime() - now) / 60000));
  if (min < 60) return `in ${min} min`;
  if (min < 48 * 60) return `in ${Math.floor(min / 60)} h ${min % 60} min`;
  return `in ${Math.round(min / 1440)} d`;
}

export const fiTime = (d: Date) =>
  d.toLocaleString("fi-FI", { timeZone: "Europe/Helsinki", weekday: "short", hour: "2-digit", minute: "2-digit" });

/** Each job's latest GitHub Actions run (public API, no token) and next start. */
export default function LiveJobs({ jobs, repo }: { jobs: Job[]; repo: string }) {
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
    <ul className="divide-y divide-[var(--line)]">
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
        let lamp = "lamp-idle";
        let state = job.inside ? `inside ${job.inside}` : job.where === "This PC" ? "scheduled task on this PC" : "—";
        if (running) {
          lamp = "lamp-run";
          state = "RUNNING";
        } else if (latest) {
          lamp = latest.conclusion === "success" ? "lamp-ok" : "lamp-bad";
          state = `${latest.conclusion?.toUpperCase()}${now !== null ? ` · ${ago(latest.updated_at, now)}` : ""}`;
        } else if (job.workflow && runs) {
          state = "no runs yet";
        } else if (job.workflow && error) {
          state = "status unavailable";
        }
        const link = running?.html_url ?? latest?.html_url;
        return (
          <li key={job.name} className="py-2.5 flex gap-3 items-start">
            <span className={`lamp ${lamp} mt-1.5`} aria-hidden="true" />
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-baseline gap-x-3">
                <span className="text-[var(--hi)] font-bold tracking-wider uppercase text-sm">{job.name}</span>
                {link ? (
                  <a href={link} target="_blank" rel="noopener noreferrer" className="text-xs text-[var(--mid)] hover:text-[var(--hi)] underline decoration-dotted">
                    {state}
                  </a>
                ) : (
                  <span className="text-xs text-[var(--dim)]">{state}</span>
                )}
              </div>
              <p className="text-xs text-[var(--dim)] truncate">{job.what}</p>
            </div>
            {next && now !== null && (
              <div className="text-right shrink-0">
                <div className="text-xs text-[var(--mid)] tabular-nums">{until(next, now)}</div>
                <div className="text-[10px] text-[var(--dim)] uppercase">
                  {fiTime(next)}{job.qstash ? " · QStash" : " · GitHub cron"}
                </div>
              </div>
            )}
          </li>
        );
      })}
      {error && <li className="py-2 text-xs text-[var(--warn)]">Live status: {error} (GitHub allows 60 lookups an hour)</li>}
    </ul>
  );
}
