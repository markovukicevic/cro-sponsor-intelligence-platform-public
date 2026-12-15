"use client";

import { profileFetch } from "../profile-routing";

import { useEffect, useState } from "react";

const LIMIT = 25;
type Trial = { id: string; registry: string; external_id: string; title: string; sponsor: string;
  program: string; status: string | null; phase: string | null; countries: string[];
  first_posted_at: string | null; last_updated_at: string | null; source_url: string };
type Result = { profile_id: string; total: number; items: Trial[] };
type Filters = { q: string; status: string; country: string; posted_from: string; posted_to: string };
const empty: Filters = { q: "", status: "", country: "", posted_from: "", posted_to: "" };
function displayDate(value: string | null) {
  return value ? new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeZone: "UTC" }).format(new Date(value)) : "Unknown";
}
function displayRegistry(value: string) {
  return value === "clinicaltrials_gov" ? "ClinicalTrials.gov" : value;
}
function displayStatus(value: string | null) {
  if (!value) return "Status unknown";
  const label = value.replaceAll("_", " ").toLowerCase();
  return label.charAt(0).toUpperCase() + label.slice(1);
}

export default function ClinicalTrials() {
  const [form, setForm] = useState<Filters>(empty);
  const [filters, setFilters] = useState<Filters>(empty);
  const [offset, setOffset] = useState(0);
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    const q = new URLSearchParams(window.location.search).get("q")?.trim().slice(0, 200);
    if (q) { const next = { ...empty, q }; queueMicrotask(() => { setForm(next); setFilters(next); }); }
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({ offset: String(offset), limit: String(LIMIT) });
    Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });
    profileFetch(`/api/backend/clinical-trials?${params}`, { signal: controller.signal, cache: "no-store" })
      .then(response => { if (!response.ok) throw new Error("Could not load trials"); return response.json(); })
      .then(setResult).catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [filters, offset]);
  function apply(next: Filters) { setResult(null); setError(false); setOffset(0); setFilters({ ...next }); }
  function page(next: number) { setResult(null); setError(false); setOffset(next); }
  return <main className="mx-auto w-full max-w-5xl px-4 py-8">
    <h1 className="mt-4 text-3xl font-semibold">Clinical Trials</h1>
    <p className="mt-2 text-sm text-zinc-500">All imported studies in the active profile. Dates refer to the first registry posting.</p>
    <form className="browse-filters my-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3" onSubmit={event => { event.preventDefault(); apply(form); }}>
      <label className="text-sm">Sponsor, study or NCT ID<input className="mt-1 w-full rounded border px-3 py-2" maxLength={200} value={form.q} onChange={event => setForm({ ...form, q: event.target.value })} /></label>
      <label className="text-sm">Status<input className="mt-1 w-full rounded border px-3 py-2" placeholder="e.g. RECRUITING" maxLength={100} value={form.status} onChange={event => setForm({ ...form, status: event.target.value })} /></label>
      <label className="text-sm">Country<input className="mt-1 w-full rounded border px-3 py-2" placeholder="e.g. Germany" maxLength={100} value={form.country} onChange={event => setForm({ ...form, country: event.target.value })} /></label>
      <label className="text-sm">First posted from<input className="mt-1 w-full rounded border px-3 py-2" type="date" value={form.posted_from} onChange={event => setForm({ ...form, posted_from: event.target.value })} /></label>
      <label className="text-sm">First posted through<input className="mt-1 w-full rounded border px-3 py-2" type="date" min={form.posted_from || undefined} value={form.posted_to} onChange={event => setForm({ ...form, posted_to: event.target.value })} /></label>
      <div className="flex items-end gap-2"><button className="rounded border px-3 py-2" type="submit">Apply filters</button><button className="rounded border px-3 py-2" type="button" onClick={() => { setForm(empty); apply(empty); }}>Clear</button></div>
    </form>
    {error && <p role="alert">Could not load studies. Try applying filters again.</p>}
    {!result && !error && <p role="status">Loading studies…</p>}
    {result && <p className="mb-3 text-sm">{result.total.toLocaleString()} matching studies · {result.profile_id}</p>}
    {result?.items.length === 0 && <p>No studies match these filters.</p>}
    {result?.items.map(study => <article key={study.id} className="mb-3 rounded-lg border p-4">
      <h2 className="font-semibold"><a className="underline" href={study.source_url} target="_blank" rel="noopener noreferrer">{study.title}</a></h2>
      <p className="mt-2 text-sm">{study.sponsor} · {study.program}</p>
      <p className="mt-3 text-sm">{study.phase ?? "Phase unknown"} · {study.countries.length ? study.countries.join(", ") : "Countries unknown"}</p>
      <p className="mt-1 text-xs text-zinc-500">First posted {displayDate(study.first_posted_at)} · Last updated {displayDate(study.last_updated_at)}</p>
      <p className="mt-3 border-t border-zinc-200 pt-2 text-xs text-zinc-500 dark:border-zinc-800">{displayRegistry(study.registry)} · {study.external_id} · {displayStatus(study.status)}</p>
    </article>)}
    {result && result.total > LIMIT && <nav className="pagination mt-5" aria-label="Clinical trial pages">
      <button disabled={offset === 0} onClick={() => page(offset - LIMIT)}>Previous</button>
      <span>Page {offset / LIMIT + 1} of {Math.ceil(result.total / LIMIT)}</span>
      <button disabled={offset + LIMIT >= result.total} onClick={() => page(offset + LIMIT)}>Next</button>
    </nav>}
  </main>;
}
