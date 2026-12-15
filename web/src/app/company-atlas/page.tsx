"use client";

import { profileFetch } from "../profile-routing";

import Link from "../profile-link";
import { Suspense, useEffect, useState } from "react";
import { usePathname, useSearchParams } from "next/navigation";
import { profileFromPath } from "../profile-routing";

const LIMIT = 25;
type Company = { id: string; name: string; domain: string | null; website_url: string | null;
  country: string | null; email: string | null; phone: string | null; address: string | null;
  sources: { country_basis?: string; registry_sponsor_id?: string; checked_pages?: string[]; registry_study?: string; registry_sponsors?: { sponsor_id: string; name: string; study_url?: string }[] }; origin?: string;
  diabetes_assessment?: { diabetes_study_linked: boolean; buyer_fit: { status: "review_buyer_fit" | "needs_validation" | "outside_scope"; reasons: string[]; studies?: { id: string; url: string; updated_at: string | null }[] } } | null };
type Result = { profile_id: string; total: number; items: Company[] };
type Refresh = { next_run_at: string | null; running: boolean; latest: { status: string; trigger: string; completed_at: string | null;
  details: { new?: number; web_search_requests?: number; cost_usd?: number; queries?: number }; error: string | null } | null };

export default function CompanyAtlas() {
  return <Suspense fallback={<p role="status">Loading Company Atlas…</p>}><CompanyAtlasContent /></Suspense>;
}

function CompanyAtlasContent() {
  const initialQuery = (useSearchParams().get("q") ?? "").slice(0, 200);
  const diabetes = profileFromPath(usePathname()) === "diabetes";
  const [input, setInput] = useState(initialQuery);
  const [query, setQuery] = useState(initialQuery);
  const [offset, setOffset] = useState(0);
  const [searchRevision, setSearchRevision] = useState(0);
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState(false);
  const [refresh, setRefresh] = useState<Refresh | null>(null);
  const [refreshError, setRefreshError] = useState(false);
  const [starting, setStarting] = useState(false);

  useEffect(() => {
    let active = true;
    const poll = () => profileFetch("/api/backend/company-atlas-refresh", { cache: "no-store" })
      .then(response => { if (!response.ok) throw new Error(); return response.json(); })
      .then(data => { if (active) { setRefresh(data); setRefreshError(false); } })
      .catch(() => { if (active) setRefreshError(true); });
    void poll();
    const timer = setInterval(poll, refresh?.running ? 5000 : 60000);
    return () => { active = false; clearInterval(timer); };
  }, [refresh?.running, diabetes]);

  async function refreshAtlas() {
    setStarting(true); setRefreshError(false);
    try {
      const response = await profileFetch("/api/backend/company-atlas-refresh", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
      if (!response.ok) throw new Error();
      setRefresh(await response.json());
    } catch { setRefreshError(true); }
    finally { setStarting(false); }
  }

  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({ q: query, offset: String(offset), limit: String(LIMIT) });
    profileFetch(`/api/backend/company-directory?${params}`, { signal: controller.signal, cache: "no-store" })
      .then(response => { if (!response.ok) throw new Error(); return response.json(); })
      .then(data => { setResult(data); setError(false); })
      .catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [query, offset, diabetes, refresh?.latest?.completed_at, searchRevision]);

  function search(nextQuery: string) { setSearchRevision(value => value + 1); setResult(null); setError(false); setOffset(0); setQuery(nextQuery); }
  function page(nextOffset: number) { setResult(null); setError(false); setOffset(nextOffset); }

  return <main className="mx-auto w-full max-w-5xl px-4 py-8">
    <p className="mt-4 text-xs font-bold uppercase tracking-[0.18em] text-[var(--accent)]">Industry directory</p>
    <h1 className="mt-2 text-3xl font-semibold">Company Atlas</h1>
    <p className="mt-2 max-w-2xl text-sm leading-6 text-zinc-600 dark:text-zinc-300">{diabetes ? "Metabolic diseases and diabetes" : "Cardiovascular"} companies from public sources, independent of the recent study and signal window. Website and contact fields appear when a source page supports them.</p>
    <Link href="/companies" className="mt-3 inline-block text-sm font-medium text-[var(--accent)] underline">View sponsors with linked studies →</Link>
    <section className="mt-6 rounded-xl border border-zinc-200 p-4 dark:border-zinc-800" aria-label="Company Atlas refresh">
      <div className="flex flex-wrap items-center gap-3"><button type="button" className="rounded border border-[var(--accent)] px-3 py-2 text-sm font-medium text-[var(--accent)] disabled:opacity-50" disabled={starting || refresh?.running} onClick={refreshAtlas}>{starting || refresh?.running ? "Refresh in progress…" : "Refresh Company Atlas"}</button>
        <p className="text-sm">Monthly schedule · next {refresh?.next_run_at ? new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short", timeZone: "Europe/Berlin" }).format(new Date(refresh.next_run_at)) : "loading…"}</p></div>
      {refresh?.latest && <p className="mt-2 text-sm">Latest {refresh.latest.trigger === "atlas_manual" ? "manual" : "scheduled"} refresh · {refresh.latest.status}{refresh.latest.details.new != null && ` · ${refresh.latest.details.new} added · ${refresh.latest.details.web_search_requests ?? 0} web searches · $${(refresh.latest.details.cost_usd ?? 0).toFixed(4)}`}</p>}
      {refresh?.latest?.error && <p className="mt-1 text-sm text-red-700 dark:text-red-300">{refresh.latest.error}</p>}
      {refreshError && <p role="alert" className="mt-2 text-sm text-red-700 dark:text-red-300">Could not check or start the Atlas refresh. Check the local service, then try again.</p>}
      <p className="mt-2 text-xs text-zinc-500">Manual refresh does not change the monthly schedule. Results also appear in Search History.</p>
    </section>
    <form className="my-6 grid grid-cols-2 gap-2 sm:flex sm:flex-wrap" onSubmit={event => { event.preventDefault(); search(input.trim()); }}>
      <label className="sr-only" htmlFor="atlas-query">Search company or domain</label>
      <input id="atlas-query" className="col-span-2 min-h-11 w-full min-w-0 rounded-md border border-zinc-300 bg-white px-3 py-2 dark:border-zinc-700 dark:bg-zinc-900 sm:w-auto sm:min-w-60" maxLength={200} placeholder="Company or domain" value={input} onChange={event => setInput(event.target.value)} />
      <button className="min-h-11 rounded-md border border-zinc-300 px-3 py-2 dark:border-zinc-700" type="submit">Search</button>
      <button className="min-h-11 rounded-md border border-zinc-300 px-3 py-2 dark:border-zinc-700" type="button" onClick={() => { setInput(""); search(""); }}>Clear</button>
    </form>
    {error && <p role="alert">Could not load Company Atlas from the local service. Refresh this page to try again.</p>}
    {!result && !error && <p role="status">Loading companies…</p>}
    {result && <p className="mb-4 text-sm">{result.total.toLocaleString()} matching entries · {result.profile_id}</p>}
    {result?.items.length === 0 && <p>No companies match this search. Try a shorter name or clear the search.</p>}
    <div className="space-y-3">{result?.items.map(company => <article key={company.id} className="rounded-xl border border-zinc-200 bg-white p-5 dark:border-zinc-800 dark:bg-zinc-900">
      <h2 className="text-lg font-semibold">{company.name}</h2>
      <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-300">{company.country ?? "Country unavailable"}{!diabetes && company.country && company.sources.country_basis === "sponsor_estimate" ? " (estimate)" : ""}{company.domain ? ` · ${company.domain}` : ""} · {company.origin === "registry_sponsor" ? "Registry sponsor" : "Official website"}</p>
      {diabetes && company.diabetes_assessment && <div className="mt-3 space-y-1 text-sm">
        <p><span className="font-medium">Diabetes study:</span> {company.diabetes_assessment.diabetes_study_linked ? "Linked registry study" : "No linked registry study"}</p>
        <p><span className="font-medium">CRO buyer fit:</span> {company.diabetes_assessment.buyer_fit.status === "review_buyer_fit" ? "Potential fit — review needed" : company.diabetes_assessment.buyer_fit.status === "outside_scope" ? "Outside current screening scope" : "Not established — validation needed"}</p>
        {!!company.diabetes_assessment.buyer_fit.studies?.length && <p><span className="font-medium">Studies used for this assessment:</span> {company.diabetes_assessment.buyer_fit.studies.map((study, i) => <span key={study.id}>{i > 0 && ", "}<a className="underline" href={study.url} target="_blank" rel="noopener noreferrer">{study.id} ↗</a>{study.updated_at && ` (registry update ${study.updated_at.slice(0, 10)})`}</span>)}</p>}
        <details className="text-xs text-zinc-500"><summary className="cursor-pointer">Screening details</summary><ul className="mt-1 list-inside list-disc">{company.diabetes_assessment.buyer_fit.reasons.map((reason, i) => <li key={i}>{reason}</li>)}</ul><p className="mt-1">A need for CRO services is not established by this screening.</p></details>
      </div>}
      <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2 text-sm">
        {company.website_url && <a className="underline" href={company.website_url} target="_blank" rel="noopener noreferrer">Official website ↗</a>}
        {!company.website_url && <span className="text-zinc-500">Official website not collected</span>}
        {company.email && <a className="underline" href={`mailto:${company.email}`}>{company.email}</a>}
        {company.phone && <a className="underline" href={`tel:${company.phone}`}>{company.phone}</a>}
        {!diabetes && typeof company.sources.registry_study === "string" && <a className="underline" href={company.sources.registry_study} target="_blank" rel="noopener noreferrer">Registry study ↗</a>}
        {company.sources.registry_sponsors?.map(sponsor => sponsor.study_url && <a key={sponsor.sponsor_id} className="underline" href={sponsor.study_url} target="_blank" rel="noopener noreferrer">{sponsor.name} study ↗</a>)}
        {company.origin === "registry_sponsor" && <Link className="underline" href={diabetes ? `/companies?q=${encodeURIComponent(company.sources.registry_sponsors?.[0]?.name ?? company.name)}${company.sources.registry_sponsor_id || company.sources.registry_sponsors?.[0]?.sponsor_id ? `&sponsor=${encodeURIComponent(company.sources.registry_sponsor_id ?? company.sources.registry_sponsors![0].sponsor_id)}` : ""}` : "/companies"}>{diabetes ? "View linked sponsor" : "Browse linked sponsors"}</Link>}
      </div>
      {company.address && <p className="mt-2 text-sm">{company.address}</p>}
      {Array.isArray(company.sources.checked_pages) && <details className="atlas-source-details mt-4 border-t border-zinc-100 pt-3 text-xs text-zinc-500 dark:border-zinc-800"><summary className="inline-flex cursor-pointer items-center gap-2 font-medium transition-colors hover:text-[var(--accent)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2">Source pages<svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" className="lead-chevron"><path d="m6 9 6 6 6-6" /></svg></summary><ul className="mt-2 space-y-1">{[...new Set(company.sources.checked_pages)].map(url => <li key={url}><a className="break-all underline" href={url} target="_blank" rel="noopener noreferrer">{url}</a></li>)}</ul></details>}
    </article>)}</div>
    {result && result.total > LIMIT && <nav className="pagination mt-6" aria-label="Company Atlas pages"><button disabled={offset === 0} onClick={() => page(offset - LIMIT)}>Previous</button><span>Page {offset / LIMIT + 1} of {Math.ceil(result.total / LIMIT)}</span><button disabled={offset + LIMIT >= result.total} onClick={() => page(offset + LIMIT)}>Next</button></nav>}
  </main>;
}
