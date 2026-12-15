"use client";

import { profileFetch } from "../profile-routing";

import { useEffect, useState } from "react";

const LIMIT = 25;
type Tender = { id: string; notice_id: string; title: string; buyer: string | null;
  stage: string | null; deadline: string | null; countries: string[];
  published_at: string | null; description: string | null; review_status: string; source_url: string };
type Result = { profile_id: string; total: number; items: Tender[] };
type Filters = { q: string; stage: string; review_status: string;
  deadline_from: string; deadline_to: string };
const empty: Filters = { q: "", stage: "", review_status: "",
  deadline_from: "", deadline_to: "" };
function displayDate(value: string | null) {
  return value ? new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeZone: "UTC" }).format(new Date(value)) : "Not stated";
}
function deadlineState(value: string | null, stage: string | null) {
  if (!value) return "No deadline stated";
  if (stage !== "Competition notice") return "Published lot deadline";
  return new Date(value.slice(0, 10) + "T23:59:59Z") < new Date() ? "Deadline elapsed" : "Upcoming deadline";
}

export default function Tenders() {
  const [form, setForm] = useState<Filters>(empty);
  const [filters, setFilters] = useState<Filters>(empty);
  const [offset, setOffset] = useState(0);
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({ offset: String(offset), limit: String(LIMIT) });
    Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });
    profileFetch(`/api/backend/tenders?${params}`, { signal: controller.signal, cache: "no-store" })
      .then(response => { if (!response.ok) throw new Error(); return response.json(); })
      .then(setResult).catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [filters, offset]);
  function apply(next: Filters) { setResult(null); setError(false); setOffset(0); setFilters({ ...next }); }
  function page(next: number) { setResult(null); setError(false); setOffset(next); }
  return <main className="mx-auto w-full max-w-5xl px-4 py-8">
    <h1 className="mt-4 text-3xl font-semibold">Tenders</h1>
    <p className="mt-2 text-sm text-zinc-500">TED notices found by the active profile. Pending notices require relevance review. Award and transparency notices are not open competitions.</p>
    <form className="browse-filters my-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3" onSubmit={event => { event.preventDefault(); apply(form); }}>
      <label className="text-sm">Buyer, title or notice ID<input className="mt-1 w-full rounded border px-3 py-2" maxLength={200} value={form.q} onChange={event => setForm({ ...form, q: event.target.value })} /></label>
      <label className="text-sm">Stage<select className="mt-1 w-full rounded border px-3 py-2" value={form.stage} onChange={event => setForm({ ...form, stage: event.target.value })}><option value="">All stages</option><option value="Competition notice">Competition notice</option><option value="Award/result notice">Award/result notice</option><option value="Voluntary ex ante transparency notice">Voluntary ex ante transparency notice</option></select></label>
      <label className="text-sm">Review status<select className="mt-1 w-full rounded border px-3 py-2" value={form.review_status} onChange={event => setForm({ ...form, review_status: event.target.value })}><option value="">All statuses</option><option value="pending">Pending review</option><option value="confirmed">Confirmed</option></select></label>
      <label className="text-sm">Deadline from<input className="mt-1 w-full rounded border px-3 py-2" type="date" value={form.deadline_from} onChange={event => setForm({ ...form, deadline_from: event.target.value })} /></label>
      <label className="text-sm">Deadline through<input className="mt-1 w-full rounded border px-3 py-2" type="date" min={form.deadline_from || undefined} value={form.deadline_to} onChange={event => setForm({ ...form, deadline_to: event.target.value })} /></label>
      <div className="flex items-end gap-2"><button className="rounded border px-3 py-2" type="submit">Apply filters</button><button className="rounded border px-3 py-2" type="button" onClick={() => { setForm(empty); apply(empty); }}>Clear</button></div>
    </form>
    {error && <p role="alert">Could not load tenders. Try applying filters again.</p>}
    {!result && !error && <p role="status">Loading tenders…</p>}
    {result && <p className="mb-3 text-sm">{result.total.toLocaleString()} matching TED notices · {result.profile_id}</p>}
    {result?.items.length === 0 && <p>No TED notices match these filters.</p>}
    {result?.items.map(tender => <article key={tender.id} className="mb-3 rounded-lg border p-4">
      <h2 className="font-semibold"><a className="underline" href={tender.source_url} target="_blank" rel="noopener noreferrer">{tender.title}</a></h2>
      <p className="mt-2 text-sm">Buyer: {tender.buyer ?? "Unknown"} · {tender.countries.join(", ") || "Geography unknown"}</p>
      <p className="mt-1 text-sm">Published {displayDate(tender.published_at)} · {deadlineState(tender.deadline, tender.stage)}: {displayDate(tender.deadline)}</p>
      {tender.description && <p className="mt-2 line-clamp-4 text-sm text-zinc-600 dark:text-zinc-400">Official notice description: {tender.description}</p>}
      <p className="mt-3 border-t border-zinc-200 pt-2 text-xs text-zinc-500 dark:border-zinc-800">TED {tender.notice_id} · {tender.review_status === "confirmed" ? "Confirmed" : "Pending review"} · {tender.stage ?? "Stage unknown"}</p>
    </article>)}
    {result && result.total > LIMIT && <nav className="pagination mt-5" aria-label="Tender pages"><button disabled={offset === 0} onClick={() => page(offset - LIMIT)}>Previous</button><span>Page {offset / LIMIT + 1} of {Math.ceil(result.total / LIMIT)}</span><button disabled={offset + LIMIT >= result.total} onClick={() => page(offset + LIMIT)}>Next</button></nav>}
  </main>;
}
