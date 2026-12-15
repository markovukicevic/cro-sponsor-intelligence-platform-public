"use client";

import { profileFetch } from "../profile-routing";

import { useEffect, useState } from "react";
import { changes, useReviewProgress, type Changeset, type ReviewStatus } from "../review-progress";
import { ApprovalIcon } from "../approval-icon";
import { periodBounds, type Period } from "../activity-period";
import { usePeriod } from "../period-context";

const LIMIT = 25;
const labels: Record<string, string> = {
  fit: "Specialty fit", upcoming_activity: "Clinical activity", program_funding: "Program funding",
  european_activity: "European activity", external_support_need: "External support need",
  evidence_quality: "Evidence quality", recency: "Recency",
};

type Result = {
  total: number;
  total_available: number;
  profile_id: string;
  items: {
    id: string; sponsor: string; program: string; score: number;
    eligibility: { status: string; reasons: string[] } | null;
    priority: { level: "high" | "medium" | "low"; reason: string; passage: string | null; sources: string[] };
    changeset: Changeset;
    reasons: { criterion: string; points: number; maximum: number; reason: string; sources: string[] }[];
    evidence: { url: string; title: string; publisher: string; date: string | null;
      claims: { status?: string; summary?: string; match_basis?: string | null } }[];
  }[];
};
type Queue = { profile_id: string; items: { id: string; changeset: Changeset }[] };

export default function Leads() {
  const [input, setInput] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [sort, setSort] = useState<"score_desc" | "score_asc" | "priority">("score_desc");
  const [reviewView, setReviewView] = useState<"to_review" | "all" | "approved">("to_review");
  const [queue, setQueue] = useState<Queue | null>(null);
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState(false);
  const [focused, setFocused] = useState("");
  const { period, setPeriod } = usePeriod();
  const { decisions, save, storageError } = useReviewProgress(queue?.profile_id);

  useEffect(() => {
    const controller = new AbortController();
    profileFetch("/api/backend/lead-review", { signal: controller.signal, cache: "no-store" })
      .then(response => { if (!response.ok) throw new Error("Cannot load review progress"); return response.json(); })
      .then(setQueue)
      .catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("lead") ?? "";
    if (/^[0-9a-f-]{36}$/i.test(id)) queueMicrotask(() => setFocused(id));
  }, []);

  useEffect(() => {
    if (!queue || decisions === null) return;
    const controller = new AbortController();
    const params = new URLSearchParams({ q: query, offset: String(offset), limit: String(LIMIT), sort });
    if (focused) params.set("lead_id", focused);
    else {
      const bounds = periodBounds(period);
      if (bounds) { params.set("activity_from", bounds.start.toISOString()); params.set("activity_to", bounds.end.toISOString()); }
    }
    const approvedIds = queue.items.filter(item => decisions[item.id]?.status === "approved").map(item => item.id);
    const settledIds = queue.items.filter(item => decisions[item.id]?.status === "approved" && changes(decisions[item.id].changeset, item.changeset).length === 0).map(item => item.id);
    const filters = reviewView === "approved" ? { include_ids: approvedIds } : reviewView === "to_review" ? { exclude_ids: settledIds } : {};
    profileFetch(`/api/backend/leads/browse?${params}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(filters), signal: controller.signal, cache: "no-store" })
      .then((response) => {
        if (!response.ok) throw new Error("Cannot load leads");
        return response.json();
      })
      .then(setResult)
      .catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [offset, query, focused, period, sort, reviewView, queue, decisions]);

  function changePage(next: number) {
    setError(false);
    setResult(null);
    setOffset(next);
  }

  return (
    <main className="mx-auto w-full max-w-5xl px-4 py-8">
      <h1 className="text-3xl font-semibold">Leads</h1>
      <p className="mt-2 text-sm text-zinc-500">Sort candidates by evidence score or funding priority. A CRO requirement is not established by this ranking.</p>
      <div className="lead-filters mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <label className="flex min-w-0 flex-col gap-1 text-sm" htmlFor="lead-review-view"><span className="font-medium">Show</span><select id="lead-review-view" className="min-h-11 w-full rounded-md border border-zinc-300 bg-white px-3 dark:border-zinc-700 dark:bg-zinc-900" value={reviewView} onChange={(event) => { changePage(0); setReviewView(event.target.value as typeof reviewView); }}><option value="to_review">To review</option><option value="all">All leads</option><option value="approved">Approved</option></select></label>
        <label className="flex min-w-0 flex-col gap-1 text-sm" htmlFor="lead-sort"><span className="font-medium">Sort by</span><select id="lead-sort" className="min-h-11 w-full rounded-md border border-zinc-300 bg-white px-3 dark:border-zinc-700 dark:bg-zinc-900" value={sort} onChange={(event) => { changePage(0); setSort(event.target.value as typeof sort); }}><option value="score_desc">Score: highest first</option><option value="score_asc">Score: lowest first</option><option value="priority">Funding priority, then score</option></select></label>
        <label className="flex min-w-0 flex-col gap-1 text-sm" htmlFor="lead-period"><span className="font-medium">Activity period</span><select id="lead-period" className="min-h-11 w-full rounded-md border border-zinc-300 bg-white px-3 dark:border-zinc-700 dark:bg-zinc-900" value={period} onChange={(event) => { setFocused(""); changePage(0); setPeriod(event.target.value as Period); }}><option value="today">Today</option><option value="yesterday">Yesterday</option><option value="7">Last 7 days</option><option value="30">Last 30 days</option><option value="all">All available</option></select></label>
      </div>
      <p className="mt-3 max-w-3xl text-sm leading-6 text-zinc-600 dark:text-zinc-300">Approved leads with changed evidence return to To review. Activity dates reflect changes observed by this app; older records without observation dates appear under All available.{focused && " Direct lead links are shown regardless of the period."}</p>
      <form className="my-5 flex flex-wrap gap-2" onSubmit={(event) => {
        event.preventDefault();
        const value = input.trim();
        if (value === query && offset === 0 && !focused) return;
        setFocused("");
        changePage(0);
        setQuery(value);
      }}>
        <label className="sr-only" htmlFor="lead-search">Search leads</label>
        <input id="lead-search" className="min-h-11 min-w-0 flex-1 rounded-md border border-zinc-300 bg-white px-3 py-2 dark:border-zinc-700 dark:bg-zinc-900 sm:max-w-sm" maxLength={200} value={input}
          placeholder="Sponsor, program or NCT ID" onChange={(event) => setInput(event.target.value)} />
        <button className="min-h-11 rounded-md border border-zinc-300 px-4 py-2 dark:border-zinc-700" type="submit">Search</button>
      </form>
      {error && <p role="alert">Could not load leads from the local service. Refresh this page to try again.</p>}
      {storageError && <p role="alert">Review progress is stored in this browser and could not be saved or read. Check browser storage settings before reviewing more leads.</p>}
      {!error && !result && <p role="status">Loading leads…</p>}
      {result && <p className="mb-3 text-sm">{result.total.toLocaleString()} matching candidates · {result.total_available.toLocaleString()} total matching search</p>}
      {result && result.total === 0 && <p className="mb-3 text-sm">No candidates in this view and period. Select All available to include records with unknown observation dates.</p>}
      {result?.items.map((lead) => {
        const previous = decisions?.[lead.id];
        const notes = previous ? changes(previous.changeset, lead.changeset) : [];
        return (
        <details key={lead.id} open={focused === lead.id || undefined} className="lead-details mb-3 rounded-lg border border-zinc-200 p-4 dark:border-zinc-800">
          <summary className="lead-summary cursor-pointer">
            <span className="lead-summary-content">
              <span className="lead-summary-topline">
                <strong className="lead-summary-sponsor">{lead.sponsor}</strong>
                <span className="lead-summary-metrics">
                  <span className="lead-summary-priority" data-priority={lead.priority.level}>{lead.priority.level.toUpperCase()} priority</span>
                  <span className="lead-summary-score">{lead.score}/{lead.reasons.reduce((total, reason) => total + reason.maximum, 0)} score</span>
                </span>
              </span>
              <span className="lead-summary-program">{lead.program}</span>
              <span className="lead-summary-hint">View details</span>
            </span>
            <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" className="lead-chevron"><path d="m6 9 6 6 6-6" /></svg>
          </summary>
          <div className="lead-review-actions mt-3 flex flex-wrap items-center gap-3 text-sm">
            <span role="status" className="lead-status" data-status={notes.length ? "pending" : previous?.status ?? "pending"}>
              {previous?.status === "approved" && !notes.length && <ApprovalIcon />}
              {notes.length ? "Needs review again" : previous?.status === "approved" ? "Approved" : previous?.status === "saved" ? "Saved for later" : previous?.status === "dismissed" ? "Dismissed" : previous?.status === "reviewed" ? "Reviewed" : "Needs review"}
            </span>
            {([["approved", "Approve lead"], ["reviewed", "Mark reviewed"], ["saved", "Save for later"], ["dismissed", "Dismiss"]] as [ReviewStatus, string][]).filter(([status]) => status !== previous?.status).map(([status, label]) => (
              <button key={status} type="button" className="lead-action" data-action={status} disabled={decisions === null}
                onClick={() => save(lead.id, status, lead.changeset)}>{status === "approved" && <ApprovalIcon />}{label}</button>
            ))}
          </div>
          {notes.length > 0 && (
            <ul className="mt-3 space-y-1 text-sm">
              {notes.map((note) => <li key={note}>{note}</li>)}
            </ul>
          )}
          {lead.eligibility && <section className="mt-4 text-sm"><h2 className="font-semibold">Diabetes buyer fit: {lead.eligibility.status === "review_buyer_fit" ? "to review" : lead.eligibility.status === "outside_scope" ? "outside scope" : "needs validation"}</h2><ul className="mt-1 list-disc pl-5">{lead.eligibility.reasons.map(reason => <li key={reason}>{reason}</li>)}</ul></section>}
          <h2 className="mt-4 font-semibold">Priority explanation</h2>
          <p className="mt-2 text-sm">{lead.priority.reason}</p>
          {lead.priority.passage && <p className="mt-2 text-sm">Source passage: {lead.priority.passage}</p>}
          {lead.priority.sources.map((url, index) => <a key={url} className="mr-2 underline text-sm" href={url}>Priority source {index + 1}</a>)}
          <h2 className="mt-4 font-semibold">Score breakdown</h2>
          <ul className="my-2 space-y-2 text-sm">
            {lead.reasons.map((item) => (
              <li key={item.criterion}>
                <strong>{labels[item.criterion] ?? item.criterion} · {item.points}/{item.maximum}</strong>
                {" · "}{item.reason}
                {item.sources.map((url, index) => (
                  <a key={url} className="ml-2 underline" href={url}>Evidence {index + 1}</a>
                ))}
              </li>
            ))}
          </ul>
          <h2 className="mt-4 font-semibold">Evidence timeline</h2>
          {lead.evidence.map((item) => (
            <article key={item.url} className="mt-2 border-t border-zinc-200 pt-2 text-sm dark:border-zinc-800">
              <p>{item.publisher}{item.date ? ` · ${item.date.slice(0, 10)}` : ""}</p>
              <a href={item.url} className="underline">{item.title}</a>
              {item.claims.status && <p>Registry status: {item.claims.status.replaceAll("_", " ")}</p>}
              {item.claims.summary && <p>{item.claims.summary}</p>}
              {item.claims.match_basis && <p>{item.claims.match_basis}</p>}
            </article>
          ))}
        </details>
      );})}
      {result && result.total > LIMIT && (
        <nav className="pagination mt-5" aria-label="Leads pages">
          <button disabled={offset === 0} onClick={() => changePage(offset - LIMIT)}>Previous</button>
          <span>Page {Math.floor(offset / LIMIT) + 1} of {Math.ceil(result.total / LIMIT)}</span>
          <button disabled={offset + LIMIT >= result.total} onClick={() => changePage(offset + LIMIT)}>Next</button>
        </nav>
      )}
    </main>
  );
}
