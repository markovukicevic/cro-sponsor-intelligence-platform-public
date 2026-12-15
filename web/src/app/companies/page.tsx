"use client";

import { profileFetch } from "../profile-routing";

import Link from "../profile-link";
import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";

const LIMIT = 25;
type Company = { id: string; name: string; country: string | null; aliases: string[];
  country_lookup_status: "processing" | "done" | "unknown" | "failed" | null;
  website_url: string | null; sponsor_kind: "company" | "other" | "uncertain" | null; program_count: number; study_count: number };
type Result = { profile_id: string; total: number; country_lookup_enabled: boolean; items: Company[] };
type LookupProgress = { classification: Record<string, number>; company_status: Record<string, number>; websites: number; countries: number; daily_usage: { cost_usd?: number } };
type Detail = { programs: { id: string; name: string; indication: string | null }[];
  recent_studies: { external_id: string; title: string; status: string | null; source_url: string }[];
  recent_confirmed_events: { program: string; title: string; url: string; source: string; date: string | null }[] };

function countryLabel(company: Company): string {
  if (company.country) return company.country;
  switch (company.country_lookup_status) {
    case null: return "Country lookup pending";
    case "processing": return "Country lookup pending";
    case "unknown": return "Country not verified";
    case "failed": return "Country lookup failed";
    default: return "Country unknown";
  }
}

export default function Companies() {
  return <Suspense fallback={<p role="status">Loading companies…</p>}><CompaniesContent /></Suspense>;
}

function CompaniesContent() {
  const params = useSearchParams();
  const initialQuery = (params.get("q") ?? "").slice(0, 200);
  const [input, setInput] = useState(initialQuery);
  const [query, setQuery] = useState(initialQuery);
  const [offset, setOffset] = useState(0);
  const [searchRevision, setSearchRevision] = useState(0);
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState(false);
  const [selected, setSelected] = useState(params.get("sponsor") ?? "");
  const [detail, setDetail] = useState<Detail | null>(null);
  const [detailError, setDetailError] = useState(false);
  const [lookupProgress, setLookupProgress] = useState<LookupProgress | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({ q: query, offset: String(offset), limit: String(LIMIT) });
    function refresh() {
      if (window.location.pathname.startsWith("/diabetes")) {
        profileFetch("/api/backend/country-lookup-progress", { signal: controller.signal, cache: "no-store" })
          .then(response => response.ok ? response.json() : null)
          .then(setLookupProgress).catch(() => {});
      }
      profileFetch(`/api/backend/companies?${params}`, { signal: controller.signal, cache: "no-store" })
        .then(response => { if (!response.ok) throw new Error(); return response.json(); })
        .then(data => { setResult(data); setError(false); })
        .catch(() => { if (!controller.signal.aborted) setError(true); });
    }
    refresh();
    return () => controller.abort();
  }, [query, offset, searchRevision]);
  useEffect(() => {
    if (!selected) return;
    const controller = new AbortController();
    profileFetch(`/api/backend/companies/${selected}`, { signal: controller.signal, cache: "no-store" })
      .then(response => { if (!response.ok) throw new Error(); return response.json(); })
      .then(setDetail).catch(() => { if (!controller.signal.aborted) setDetailError(true); });
    return () => controller.abort();
  }, [selected]);
  function reset(nextOffset: number) { setSearchRevision(value => value + 1); setResult(null); setError(false); setOffset(nextOffset); setSelected(""); setDetail(null); }
  function choose(id: string) { setSelected(id === selected ? "" : id); setDetail(null); setDetailError(false); }
  return <main className="mx-auto w-full max-w-5xl px-4 py-8">
    <h1 className="mt-4 text-3xl font-semibold">Companies</h1>
    <p className="mt-2 text-sm text-zinc-500">Sponsors with linked programs and studies in the active profile. Registry sponsors may be companies, hospitals, universities, or individuals; their type is not yet verified.</p>
    <Link href="/company-atlas" className="mt-3 inline-block text-sm font-medium text-[var(--accent)] underline">Explore Company Atlas →</Link>
    <form className="my-5 flex flex-wrap gap-2" onSubmit={event => { event.preventDefault(); reset(0); setQuery(input.trim()); }}>
      <label className="sr-only" htmlFor="company-query">Search company or alias</label>
      <input id="company-query" className="rounded border px-3 py-2" maxLength={200} placeholder="Company or alias" value={input} onChange={event => setInput(event.target.value)} />
      <button className="rounded border px-3 py-2" type="submit">Search</button>
      <button className="rounded border px-3 py-2" type="button" onClick={() => { setInput(""); reset(0); setQuery(""); }}>Clear</button>
    </form>
    {error && <p role="alert">Could not load companies. Try searching again.</p>}
    {!result && !error && <p role="status">Loading companies…</p>}
    {result && <p className="mb-3 text-sm">{result.total.toLocaleString()} matching sponsors · {result.profile_id}</p>}
    {result && !result.country_lookup_enabled && <p className="mb-3 text-sm" role="status">Automatic country lookup is paused. Pending records will remain in the queue.</p>}
    {result?.profile_id === "diabetes" && lookupProgress && <p className="mb-3 text-sm" role="status">Diabetes country lookup · {lookupProgress.company_status.done ?? 0} countries found · {lookupProgress.company_status.unknown ?? 0} unresolved · {lookupProgress.company_status.pending ?? 0} waiting · ${lookupProgress.daily_usage.cost_usd?.toFixed(4) ?? "0.0000"} accounted today</p>}
    {result?.items.length === 0 && <p>No companies match this search.</p>}
    {result?.items.map(company => <article key={company.id} className="mb-3 rounded-lg border p-4">
      <button className="inline-flex items-center gap-2 text-left font-semibold transition-colors hover:text-[var(--accent)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2" type="button" aria-expanded={selected === company.id} aria-controls={`company-details-${company.id}`} onClick={() => choose(company.id)}>
        {company.name}
        <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" className={`shrink-0 transition-transform motion-reduce:transition-none ${selected === company.id ? "rotate-180" : ""}`}><path d="m6 9 6 6 6-6" /></svg>
      </button>
      <p className="mt-1 text-sm">{countryLabel(company)} · {company.program_count} programs · {company.study_count} studies</p>
      {company.aliases.length > 0 && <p className="mt-1 text-xs text-zinc-500">Aliases: {company.aliases.join(", ")}</p>}
      {company.website_url && <a className="mt-1 block text-sm underline" href={company.website_url} target="_blank" rel="noopener noreferrer">Company website</a>}
      {selected === company.id && <div id={`company-details-${company.id}`} className="mt-4 border-t pt-3 text-sm">
        {detailError && <p role="alert">Could not load company details.</p>}
        {!detail && !detailError && <p role="status">Loading details…</p>}
        {detail && <>
          <h2 className="font-semibold">Programs ({detail.programs.length})</h2>
          <ul className="mt-1 list-inside list-disc">{detail.programs.map(program => <li key={program.id}>{program.name}{program.indication ? ` · ${program.indication}` : ""}</li>)}</ul>
          <h2 className="mt-4 font-semibold">Recent studies (up to 10)</h2>
          {detail.recent_studies.length ? <ul className="mt-1 list-inside list-disc">{detail.recent_studies.map(study => <li key={study.external_id}><a className="underline" href={study.source_url} target="_blank" rel="noopener noreferrer">{study.external_id} · {study.title}</a> · {study.status ?? "Status unknown"}</li>)}</ul> : <p>No linked studies.</p>}
          <Link className="mt-2 block underline" href={`/clinical-trials?q=${encodeURIComponent(company.name)}`}>Browse all studies for this sponsor</Link>
          <h2 className="mt-4 font-semibold">Recent confirmed events (up to 20)</h2>
          {detail.recent_confirmed_events.length ? <ul className="mt-1 list-inside list-disc">{detail.recent_confirmed_events.map((event, index) => <li key={`${event.url}-${index}`}><a className="underline" href={event.url} target="_blank" rel="noopener noreferrer">{event.title}</a> · {event.program} · {event.source}</li>)}</ul> : <p>No confirmed external events linked yet.</p>}
        </>}
      </div>}
    </article>)}
    {result && result.total > LIMIT && <nav className="pagination mt-5" aria-label="Company pages"><button disabled={offset === 0} onClick={() => reset(offset - LIMIT)}>Previous</button><span>Page {offset / LIMIT + 1} of {Math.ceil(result.total / LIMIT)}</span><button disabled={offset + LIMIT >= result.total} onClick={() => reset(offset + LIMIT)}>Next</button></nav>}
  </main>;
}
