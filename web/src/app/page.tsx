"use client";

import { profileFetch, profileFromPath } from "./profile-routing";
import { usePathname } from "next/navigation";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "./profile-link";
import { Icon } from "./dashboard-icon";
import DashboardSectionHeading from "./dashboard-section-heading";
import RegistryLeads from "./registry-leads";
import type { Period } from "./activity-period";
import { usePeriod } from "./period-context";

const sourceNames: Record<string, string> = {
  clinicaltrials_gov: "ClinicalTrials.gov", company_news: "Company news",
  openrouter_web_search: "OpenRouter Web Search", tavily_search: "Tavily Search (historical)",
  eib: "EIB", cordis: "CORDIS", ted: "TED",
};

const sourceDescriptions: Record<string, string> = {
  clinicaltrials_gov: "Public registry of clinical studies.",
  company_news: "Announcements from company newsrooms.",
  openrouter_web_search: "Discovers original company announcements on the web.",
  tavily_search: "Previous web-search provider; historical results only.",
  eib: "European Investment Bank — financing and investment projects.",
  cordis: "Community Research and Development Information Service — EU-funded research projects.",
  ted: "Tenders Electronic Daily — public procurement notices in Europe.",
};

const statusDescriptions: Record<string, string> = {
  queued: "Waiting to be checked.",
  running: "Currently being checked.",
  completed: "Finished without reported errors.",
  partial: "Some results were collected, but there were errors.",
  failed: "Could not complete the check.",
  unconfigured: "Required setup is missing; this source was not checked.",
};

export default function Home() {
  const diabetes = profileFromPath(usePathname()) === "diabetes";
  const [apiReady, setApiReady] = useState<boolean | null>(null);
  const [profileName, setProfileName] = useState("Loading profile…");
  const [sources, setSources] = useState<string[]>([]);
  const [run, setRun] = useState<{
    id: string; status: string; trigger: string;
    sources: { key: string; status: string; seen: number; new: number | null; updated: number | null; queued: number | null; cost_usd: number | null; web_search_requests: number | null; stale: number | null; unknown_date: number | null; outside_routes: number | null; already_stored: number | null; irrelevant: number | null; limit_skipped: number | null; error: string | null }[];
  } | null>(null);
  const [searchError, setSearchError] = useState(false);
  const [statusError, setStatusError] = useState(false);
  const [starting, setStarting] = useState(false);
  const [lastSearch, setLastSearch] = useState<{ duration: number; status: string; cost: number | null } | null>(null);
  const historyVersion = useRef<string | null>(null);
  const historyInFlight = useRef(false);
  const { period, setPeriod } = usePeriod();
  const [schedule, setSchedule] = useState<{ interval_days: number; next_run_at: string | null } | null>(null);
  const running = run?.status === "running";

  const refresh = useCallback(async (signal?: AbortSignal) => {
      try {
        const options = { signal, cache: "no-store" } as const;
        const [response, scheduleResponse] = await Promise.all([
          profileFetch("/api/backend/manual-search", options),
          profileFetch("/api/backend/search-schedule", options),
        ]);
        if (!response.ok || !scheduleResponse.ok) throw new Error();
        const [latestRun, nextSchedule] = await Promise.all([response.json(), scheduleResponse.json()]);
        if (signal?.aborted) return;
        setRun(latestRun);
        setSchedule(nextSchedule);
        setStatusError(false);
        const historyKey = latestRun ? `${latestRun.id}:${latestRun.status}` : "none";
        if (historyVersion.current === historyKey || historyInFlight.current) return;
        historyInFlight.current = true;
        try {
          const historyResponse = await profileFetch("/api/backend/search-history?limit=100", options);
          if (!historyResponse.ok) throw new Error();
          const history = await historyResponse.json() as { items: { trigger: string; status: string; started_at: string | null; completed_at: string | null; sources: { key: string; cost_usd: number | null }[] }[] };
          if (signal?.aborted) return;
          const latest = history.items.find(item => ["dashboard", "scheduled"].includes(item.trigger) && item.started_at && item.completed_at);
          const duration = latest ? (Date.parse(latest.completed_at!) - Date.parse(latest.started_at!)) / 1000 : NaN;
          setLastSearch(latest && Number.isFinite(duration) && duration >= 0 ? {
            duration: Math.round(duration), status: latest.status,
            cost: latest.sources.find(source => source.key === "openrouter_web_search")?.cost_usd ?? null,
          } : null);
          historyVersion.current = historyKey;
        } catch {
          // Keep the last known summary and retry on the next refresh.
        } finally {
          historyInFlight.current = false;
        }
      } catch {
        if (!signal?.aborted) setStatusError(true);
      }
  }, []);

  useEffect(() => {
    const request = new AbortController();
    void Promise.resolve().then(() => refresh(request.signal));
    const timer = window.setInterval(() => void refresh(request.signal), running ? 1500 : 10000);
    return () => {
      request.abort();
      window.clearInterval(timer);
    };
  }, [refresh, running]);

  async function startSearch() {
    setStarting(true);
    setSearchError(false);
    try {
      const response = await profileFetch("/api/backend/manual-search", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: "{}",
      });
      if (!response.ok) throw new Error();
      setRun(await response.json());
    } catch {
      setSearchError(true);
    } finally {
      setStarting(false);
    }
  }

  useEffect(() => {
    const controller = new AbortController();

    async function readLocalProfile() {
      try {
        const [healthResponse, profileResponse] = await Promise.all([
          profileFetch("/api/backend/health/ready", { signal: controller.signal }),
          profileFetch("/api/backend/profile", { signal: controller.signal }),
        ]);
        if (!healthResponse.ok || !profileResponse.ok) {
          throw new Error("Local API is unavailable");
        }
        const profile = (await profileResponse.json()) as { name?: string; sources: string[] };
        if (profile.name) setProfileName(profile.name);
        setSources(profile.sources);
        setApiReady(true);
      } catch {
        if (!controller.signal.aborted) setApiReady(false);
      }
    }

    void readLocalProfile();
    return () => controller.abort();
  }, []);

  return (
    <main className="min-h-screen px-4 pb-10 pt-5 sm:px-6 lg:px-8 lg:pt-8">
        <div className="mx-auto max-w-[1440px]">
          <header className="flex flex-col gap-5 border-b border-zinc-200 pb-6 dark:border-zinc-800 md:flex-row md:items-end md:justify-between">
            <div>
              <div className="mb-2 flex flex-wrap items-center gap-2">
                <span className="rounded bg-zinc-200/70 px-2 py-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300">
                  Local pilot
                </span>
                <span className="inline-flex items-center gap-1.5 text-xs text-zinc-500">
                  <span
                    className={`h-1.5 w-1.5 rounded-full ${apiReady ? "bg-emerald-500" : apiReady === false ? "bg-amber-500" : "bg-zinc-400"}`}
                  />
                  {apiReady ? "Local API connected" : apiReady === false ? "Local API unavailable" : "Checking local API"}
                </span>
              </div>
              <h1 className="text-3xl font-semibold tracking-tight">Dashboard</h1>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <span className="rounded bg-white px-2 py-1 text-xs font-medium text-zinc-600 ring-1 ring-zinc-200 dark:bg-zinc-900 dark:text-zinc-300 dark:ring-zinc-800">
                  Active pilot
                </span>
                <span className="text-sm font-medium">{profileName}</span>
              </div>
            </div>
            <div className="flex flex-col items-start gap-2 md:items-end">
              <button
                type="button"
                onClick={startSearch}
                disabled={starting || running}
                className="dashboard-search enabled:cursor-pointer inline-flex w-full items-center justify-center gap-2 rounded-md px-4 py-2.5 text-sm font-medium transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 md:w-auto"
              >
                <Icon name="search" size={17} />
                {starting || running ? "Search in progress…" : "Run Search"}
              </button>
              <div className="text-xs leading-5 text-zinc-500 md:text-right">
                <p>{schedule ? <>Automatic search every {schedule.interval_days} days{schedule.next_run_at ? <> · Next: <time dateTime={schedule.next_run_at}>{new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short", timeZone: "Europe/Berlin" }).format(new Date(schedule.next_run_at))} Berlin time</time></> : " · Next run unavailable"}</> : "Automatic search schedule unavailable"}</p>
                <p>Manual searches do not change the schedule.</p>
              </div>
              <p className="max-w-sm text-xs leading-5 text-zinc-500 md:text-right">
                {lastSearch ? <>Last finished search ({lastSearch.status}): {lastSearch.duration} sec · {lastSearch.cost !== null ? `reported OpenRouter cost $${lastSearch.cost.toFixed(4)}` : "OpenRouter cost unavailable"}. Duration and cost can vary.</> : "Search duration and OpenRouter cost vary. No previous results available."}
              </p>
            </div>
          </header>

          {(searchError || statusError) && (
            <div role="alert" className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--status-danger-border)] bg-[var(--status-danger-bg)] px-4 py-3 text-sm text-[var(--status-danger-text)]">
              <p>{searchError ? "Could not start the search. Check the latest search status before trying again." : "Could not load the latest search status. Check your connection and try again."}</p>
              <button type="button" onClick={searchError ? startSearch : () => void refresh()} disabled={starting || (searchError && running)} className="rounded border border-current px-3 py-1 font-medium transition-colors enabled:hover:bg-black/5 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-50 dark:enabled:hover:bg-white/10">Try again</button>
            </div>
          )}
          <div id="latest-search" className="scroll-mt-5">
          {run && (
            <section className="mt-5 rounded-lg border border-zinc-200 p-4 dark:border-zinc-800 sm:p-5">
              <DashboardSectionHeading icon="history" iconAfter>Latest search</DashboardSectionHeading>
              <p aria-live="polite" className="mt-2 text-sm capitalize">{run.trigger === "scheduled" ? "Scheduled" : "Manual"} · {run.status}</p>
              {diabetes && run.status === "partial" && <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">Some sources completed; others need attention. {run.sources.filter(source => source.status !== "completed").map(source => `${sourceNames[source.key] ?? source.key}: ${source.error ?? source.status}`).join(" · ")}</p>}
              <details className="atlas-source-details dashboard-search-details mt-2">
                <summary className="inline-flex cursor-pointer items-center gap-2 text-sm font-medium text-[var(--accent)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2">
                  Search details
                  <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" className="lead-chevron"><path d="m6 9 6 6 6-6" /></svg>
                </summary>
              <ul className="mt-2 space-y-2 border-t border-zinc-200 pt-3 text-sm dark:border-zinc-800">
                {run.sources.map((source) => (
                  <li key={source.key}>
                    <strong>{sourceNames[source.key] ?? source.key}</strong>
                    {" · "}{source.status}
                    {statusDescriptions[source.status] && <span className="text-zinc-600 dark:text-zinc-400"> — {statusDescriptions[source.status]}</span>}
                    {source.new !== null && <> · {source.new} new · {source.updated} updated · {source.seen} checked</>}
                    {source.key === "openrouter_web_search" && <> · {source.seen} distinct links found{source.web_search_requests != null && <> · {source.web_search_requests} search requests</>}{source.cost_usd != null && <> · ${source.cost_usd.toFixed(4)}</>}</>}
                    {source.queued != null && <> · {source.queued} added to Candidates to review</>}
                    {source.stale != null && source.stale > 0 && <> · {source.stale} outside date window</>}
                    {source.unknown_date != null && source.unknown_date > 0 && <> · {source.unknown_date} without verified date</>}
                    {source.outside_routes != null && source.outside_routes > 0 && <> · {source.outside_routes} outside approved publisher routes</>}
                    {source.already_stored != null && source.already_stored > 0 && <> · {source.already_stored} already stored</>}
                    {source.irrelevant != null && source.irrelevant > 0 && <> · {source.irrelevant} outside profile</>}
                    {source.limit_skipped != null && source.limit_skipped > 0 && <> · {source.limit_skipped} beyond fetch limit</>}
                    {source.error && <p className="text-red-700 dark:text-red-300">{source.error}</p>}
                  </li>
                ))}
              </ul>
              </details>
            </section>
          )}
          </div>

          <div className="mt-5 flex flex-wrap items-center gap-2 text-sm"><label htmlFor="activity-period">Activity period</label><select id="activity-period" className="activity-period-select rounded border py-2" value={period} onChange={event => setPeriod(event.target.value as Period)}><option value="today">Today</option><option value="yesterday">Yesterday</option><option value="7">Last 7 days</option><option value="30">Last 30 days</option><option value="all">All available</option></select></div>
          <RegistryLeads key={run && !running ? run.id : "latest"} period={period} />
          <div className="mt-6 grid gap-6 2xl:grid-cols-[minmax(0,1.7fr)_minmax(300px,0.8fr)]">
            <section className="rounded-lg border border-zinc-200 p-5 dark:border-zinc-800">
              <DashboardSectionHeading icon="leads">Ranked leads</DashboardSectionHeading>
              <p className="mt-2 text-sm text-zinc-500">See candidate scores and the original evidence behind them.</p>
              <Link className="mt-3 inline-block font-medium underline" href="/leads">Open Leads</Link>
            </section>

            <div className="space-y-6">
              <section className="rounded-lg border border-zinc-200 bg-white p-5 dark:border-zinc-800 dark:bg-zinc-950">
                <div className="mb-4 flex items-center justify-between gap-3">
                  <div>
                    <DashboardSectionHeading icon="sources">Source coverage</DashboardSectionHeading>
                    <p className="mt-1 text-xs text-zinc-500">Configured for this profile</p>
                  </div>
                  <span className="text-xs font-mono text-zinc-500">{sources.length} sources</span>
                </div>
                <ul className="divide-y divide-zinc-100 dark:divide-zinc-900">
                  {sources.map((source) => (
                    <li key={source} className="py-2.5 text-xs">
                      <span className="font-medium text-zinc-700 dark:text-zinc-300">{sourceNames[source] ?? source}</span>
                      {sourceDescriptions[source] && <p className="mt-1 leading-5 text-zinc-600 dark:text-zinc-400">{sourceDescriptions[source]}</p>}
                    </li>
                  ))}
                </ul>
                <p className="mt-3 border-t border-zinc-100 pt-3 text-[11px] leading-5 text-zinc-500 dark:border-zinc-900">
                  Registry candidates appear above. Other sources are pending.
                </p>
              </section>
            </div>
          </div>

          <footer className="mt-8 flex flex-wrap items-center justify-between gap-2 text-[11px] text-zinc-500">
            <span>{profileName}</span>
            <span>Local pilot</span>
          </footer>
        </div>
    </main>
  );
}
