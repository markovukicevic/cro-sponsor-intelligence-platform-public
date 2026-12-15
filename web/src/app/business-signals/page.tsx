"use client";

import { profileFetch } from "../profile-routing";

import { useEffect, useState } from "react";

const LIMIT = 25;
type Signal = { id: string; type: string; title: string; sponsor: string; program: string;
  summary: string | null; date: string | null; publisher: string; url: string };
type Result = { profile_id: string; total: number; items: Signal[] };
type Filters = { q: string; signal_type: string; dated_from: string; dated_to: string };
const empty: Filters = { q: "", signal_type: "", dated_from: "", dated_to: "" };
function displayDate(value: string | null) {
  return value ? new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeZone: "UTC" }).format(new Date(value)) : "Date unknown";
}
function label(value: string) { return value.replaceAll("_", " "); }

export default function BusinessSignals() {
  const [form, setForm] = useState<Filters>(empty);
  const [filters, setFilters] = useState<Filters>(empty);
  const [offset, setOffset] = useState(0);
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({ offset: String(offset), limit: String(LIMIT) });
    Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });
    profileFetch(`/api/backend/business-signals?${params}`, { signal: controller.signal, cache: "no-store" })
      .then(response => { if (!response.ok) throw new Error(); return response.json(); })
      .then(setResult).catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [filters, offset]);
  function apply(next: Filters) { setResult(null); setError(false); setOffset(0); setFilters({ ...next }); }
  function page(next: number) { setResult(null); setError(false); setOffset(next); }
  return <main className="mx-auto w-full max-w-5xl px-4 py-8">
    <h1 className="mt-4 text-3xl font-semibold">Business Signals</h1>
    <p className="mt-2 text-sm text-zinc-500">Reviewed company announcements linked to programs. Structured signal types appear when available. Funding has its own view.</p>
    <form className="browse-filters my-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3" onSubmit={event => { event.preventDefault(); apply(form); }}>
      <label className="text-sm">Sponsor, program or title<input className="mt-1 w-full rounded border px-3 py-2" maxLength={200} value={form.q} onChange={event => setForm({ ...form, q: event.target.value })} /></label>
      <label className="text-sm">Type<select className="mt-1 w-full rounded border px-3 py-2" value={form.signal_type} onChange={event => setForm({ ...form, signal_type: event.target.value })}><option value="">All types</option><option value="company_announcement">Company announcement</option><option value="trial_progress">Trial progress</option></select></label>
      <label className="text-sm">Event from<input className="mt-1 w-full rounded border px-3 py-2" type="date" value={form.dated_from} onChange={event => setForm({ ...form, dated_from: event.target.value })} /></label>
      <label className="text-sm">Event through<input className="mt-1 w-full rounded border px-3 py-2" type="date" min={form.dated_from || undefined} value={form.dated_to} onChange={event => setForm({ ...form, dated_to: event.target.value })} /></label>
      <div className="flex items-end gap-2"><button className="rounded border px-3 py-2" type="submit">Apply filters</button><button className="rounded border px-3 py-2" type="button" onClick={() => { setForm(empty); apply(empty); }}>Clear</button></div>
    </form>
    {error && <p role="alert">Could not load business signals. Try applying filters again.</p>}
    {!result && !error && <p role="status">Loading business signals…</p>}
    {result && <p className="mb-3 text-sm">{result.total.toLocaleString()} matching signals · {result.profile_id}</p>}
    {result?.items.length === 0 && <p>No reviewed signals match these filters.</p>}
    {result?.items.map(signal => <article key={signal.id} className="mb-3 rounded-lg border p-4">
      <h2 className="font-semibold"><a className="underline" href={signal.url} target="_blank" rel="noopener noreferrer">{signal.title}</a></h2>
      <p className="mt-2 text-sm">{signal.sponsor} · {signal.program}</p>
      {signal.summary && <p className="mt-2 text-sm">{signal.summary}</p>}
      <p className="mt-3 border-t border-zinc-200 pt-2 text-xs capitalize text-zinc-500 dark:border-zinc-800">{label(signal.type)} · {displayDate(signal.date)} · {signal.publisher}</p>
    </article>)}
    {result && result.total > LIMIT && <nav className="pagination mt-5" aria-label="Business signal pages"><button disabled={offset === 0} onClick={() => page(offset - LIMIT)}>Previous</button><span>Page {offset / LIMIT + 1} of {Math.ceil(result.total / LIMIT)}</span><button disabled={offset + LIMIT >= result.total} onClick={() => page(offset + LIMIT)}>Next</button></nav>}
  </main>;
}
