"use client";

import { profileFetch } from "./profile-routing";
import { useEffect, useState } from "react";

type Outcome = { key: string; status: string; checked: number; new: number | null;
  queries?: number | null;
  updated: number | null; queued: number | null; cost_usd: number | null;
  web_search_requests: number | null; stale: number | null; unknown_date: number | null;
  outside_routes: number | null; already_stored: number | null; irrelevant: number | null;
  limit_skipped: number | null; error: string | null };
type Source = { key: string; name: string; url: string; method: string; configuration: string;
  latest: Outcome | null; last_success_at: string | null; publisher_hosts: string[] };
type Run = { id: string; trigger: string; status: string; created_at: string;
  started_at: string | null; completed_at: string | null; sources: Outcome[] };
type Data = { profile: string; total?: number; items: (Source | Run)[] };
function date(value: string | null) {
  return value ? new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short", timeZone: "Europe/Berlin" }).format(new Date(value)) : "Unavailable";
}
function Result({ value }: { value: Outcome }) {
  return <div className="my-2 text-sm"><strong>{value.key}</strong> · {value.status} · {value.checked} checked
    {value.new != null && <> · {value.new} new</>}
    {value.queries != null && <> · {value.queries} queries</>}
    {value.updated != null && <> · {value.updated} updated</>}
    {value.queued != null && <> · {value.queued} added to Candidates to review</>}
    {value.cost_usd != null && <> · ${value.cost_usd.toFixed(4)} · {value.web_search_requests ?? 0} web searches</>}
    {value.stale != null && value.stale > 0 && <> · {value.stale} outside date window</>}
    {value.unknown_date != null && value.unknown_date > 0 && <> · {value.unknown_date} without verified date</>}
    {value.outside_routes != null && value.outside_routes > 0 && <> · {value.outside_routes} outside approved publisher routes</>}
    {value.already_stored != null && value.already_stored > 0 && <> · {value.already_stored} already stored</>}
    {value.irrelevant != null && value.irrelevant > 0 && <> · {value.irrelevant} outside profile</>}
    {value.limit_skipped != null && value.limit_skipped > 0 && <> · {value.limit_skipped} beyond fetch limit</>}
    {value.error && <p className="text-red-700 dark:text-red-300">{value.error}</p>}
  </div>;
}
export default function SourceHistory({ mode }: { mode: "sources" | "search-history" }) {
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState(false);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    profileFetch(`/api/backend/${mode}?offset=${offset}&limit=20`, { signal: controller.signal, cache: "no-store" })
      .then(response => { if (!response.ok) throw new Error(); return response.json(); })
      .then(setData).catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [mode, offset, revision]);
  function reload(next: number) {
    setData(null); setError(false); setOffset(next); setRevision(value => value + 1);
  }
  return <main className="mx-auto w-full max-w-5xl px-4 py-8">
    <h1 className="mt-4 text-3xl font-semibold">{mode === "sources" ? "Sources" : "Search History"}</h1>
    <p className="mt-2 text-sm">{data?.profile && <>{data.profile} · </>}Times shown in Europe/Berlin</p>
    <button className="my-4 min-h-11 rounded-md border border-zinc-300 px-4 py-2 dark:border-zinc-700" onClick={() => reload(offset)}>Refresh</button>
    {error && <p role="alert">Could not load this view. Refresh to try again.</p>}
    {!data && !error && <p role="status">Loading…</p>}
    {data?.items.length === 0 && <p>{mode === "sources" ? "No sources are available for this profile." : "No search runs recorded yet."}</p>}
    {mode === "sources" && (data?.items as Source[] | undefined)?.map(source => <article key={source.key} className="mb-3 rounded-lg border border-zinc-200 p-4 dark:border-zinc-800">
      <h2 className="font-semibold">{source.url ? <a className="underline" href={source.url}>{source.name}</a> : source.name}</h2>
      <p className="mt-1 text-sm">Configuration · {source.configuration.replaceAll("_", " ")}</p>
      <p className="mt-1 text-sm">{source.method}</p>
      {source.publisher_hosts.length > 0 && <p className="mt-1 text-sm">Publisher hosts · {source.publisher_hosts.join(", ")}</p>}
      <p className="mt-2 text-sm">Last successful recorded check · {date(source.last_success_at)}</p>
      {source.latest ? <Result value={source.latest} /> : <p className="mt-1 text-sm">{source.key === "company_news" ? "Checked through web discovery runs" : "No recorded run outcome"}</p>}
    </article>)}
    {mode === "search-history" && <>
      {data && <p className="mb-3 text-sm">{data.total} recorded runs</p>}
      {(data?.items as Run[] | undefined)?.map(run => <details key={run.id} className="lead-details mb-3 rounded-lg border border-zinc-200 p-4 dark:border-zinc-800">
        <summary className="lead-summary min-h-11 cursor-pointer"><span>{date(run.started_at ?? run.created_at)} · {run.trigger === "dashboard" ? "Manual" : run.trigger} · {run.status}</span><svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" className="lead-chevron"><path d="m6 9 6 6 6-6" /></svg></summary>
        <p className="mt-3 break-all text-xs">Run {run.id}</p>
        <p className="mt-2 text-sm">Started · {date(run.started_at)}</p><p className="text-sm">Completed · {date(run.completed_at)}</p>
        {run.started_at && run.completed_at && <p className="text-sm">Duration · {Math.round((Date.parse(run.completed_at) - Date.parse(run.started_at)) / 1000)} seconds</p>}
        {run.sources.map(source => <Result key={source.key} value={source} />)}
        {run.sources.length === 0 && <p>No per-source outcomes were recorded.</p>}
      </details>)}
      {data && (data.total ?? 0) > 20 && <nav className="pagination mt-5" aria-label="Search history pages">
        <button disabled={offset === 0} onClick={() => reload(offset - 20)}>Previous</button>
        <span>Page {offset / 20 + 1} of {Math.ceil((data.total ?? 0) / 20)}</span>
        <button disabled={offset + 20 >= (data.total ?? 0)} onClick={() => reload(offset + 20)}>Next</button>
      </nav>}
    </>}
  </main>;
}
