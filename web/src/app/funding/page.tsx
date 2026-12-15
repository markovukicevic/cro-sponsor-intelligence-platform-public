"use client";

import { profileFetch } from "../profile-routing";

import { useEffect, useState } from "react";

const LIMIT = 25;
type FundingRecord = { id: string; title: string; sponsor: string; program: string;
  amount: string | null; funding_type: string | null; investors: string[];
  intended_use: string | null; announced_at: string | null; source_key: string;
  publisher: string; source_url: string };
type Result = { profile_id: string; total: number; items: FundingRecord[] };
type Filters = { q: string; source: string; dated_from: string; dated_to: string };
const empty: Filters = { q: "", source: "", dated_from: "", dated_to: "" };
function displayDate(value: string | null) {
  return value ? new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeZone: "UTC" }).format(new Date(value)) : "Date unknown";
}

export default function Funding() {
  const [form, setForm] = useState<Filters>(empty);
  const [filters, setFilters] = useState<Filters>(empty);
  const [offset, setOffset] = useState(0);
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({ offset: String(offset), limit: String(LIMIT) });
    Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });
    profileFetch(`/api/backend/funding?${params}`, { signal: controller.signal, cache: "no-store" })
      .then(response => { if (!response.ok) throw new Error(); return response.json(); })
      .then(setResult).catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [filters, offset]);
  function apply(next: Filters) { setResult(null); setError(false); setOffset(0); setFilters({ ...next }); }
  function page(next: number) { setResult(null); setError(false); setOffset(next); }
  return <main className="mx-auto w-full max-w-5xl px-4 py-8">
    <h1 className="mt-4 text-3xl font-semibold">Funding</h1>
    <p className="mt-2 text-sm text-zinc-500">Confirmed EIB financing and CORDIS grants linked to programs. An amount refers to the source project, not necessarily a particular study or coordinator share.</p>
    <form className="browse-filters my-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3" onSubmit={event => { event.preventDefault(); apply(form); }}>
      <label className="text-sm">Sponsor, program or title<input className="mt-1 w-full rounded border px-3 py-2" maxLength={200} value={form.q} onChange={event => setForm({ ...form, q: event.target.value })} /></label>
      <label className="text-sm">Source<select className="mt-1 w-full rounded border px-3 py-2" value={form.source} onChange={event => setForm({ ...form, source: event.target.value })}><option value="">All sources</option><option value="eib">EIB</option><option value="cordis">CORDIS</option></select></label>
      <label className="text-sm">Announced from<input className="mt-1 w-full rounded border px-3 py-2" type="date" value={form.dated_from} onChange={event => setForm({ ...form, dated_from: event.target.value })} /></label>
      <label className="text-sm">Announced through<input className="mt-1 w-full rounded border px-3 py-2" type="date" min={form.dated_from || undefined} value={form.dated_to} onChange={event => setForm({ ...form, dated_to: event.target.value })} /></label>
      <div className="flex items-end gap-2"><button className="rounded border px-3 py-2" type="submit">Apply filters</button><button className="rounded border px-3 py-2" type="button" onClick={() => { setForm(empty); apply(empty); }}>Clear</button></div>
    </form>
    {error && <p role="alert">Could not load funding. Try applying filters again.</p>}
    {!result && !error && <p role="status">Loading funding…</p>}
    {result && <p className="mb-3 text-sm">{result.total.toLocaleString()} confirmed funding records · {result.profile_id}</p>}
    {result?.items.length === 0 && <p>No confirmed funding matches these filters. Pending projects remain in Needs review.</p>}
    {result?.items.map(record => <article key={record.id} className="mb-3 rounded-lg border p-4">
      <h2 className="font-semibold"><a className="underline" href={record.source_url} target="_blank" rel="noopener noreferrer">{record.title}</a></h2>
      <p className="mt-2 text-sm">{record.sponsor} · {record.program}</p>
      <p className="mt-1 text-sm">{record.amount ?? "Amount not disclosed"} · {record.publisher}</p>
      {record.investors.length > 0 && <p className="mt-1 text-sm">Funding parties: {record.investors.join(", ")}</p>}
      {record.intended_use && <p className="mt-2 text-sm">{record.intended_use}</p>}
      <p className="mt-3 border-t border-zinc-200 pt-2 text-xs text-zinc-500 dark:border-zinc-800">{record.source_key.toUpperCase()} · {record.funding_type ?? "Funding"} · {displayDate(record.announced_at)}</p>
    </article>)}
    {result && result.total > LIMIT && <nav className="pagination mt-5" aria-label="Funding pages"><button disabled={offset === 0} onClick={() => page(offset - LIMIT)}>Previous</button><span>Page {offset / LIMIT + 1} of {Math.ceil(result.total / LIMIT)}</span><button disabled={offset + LIMIT >= result.total} onClick={() => page(offset + LIMIT)}>Next</button></nav>}
  </main>;
}
