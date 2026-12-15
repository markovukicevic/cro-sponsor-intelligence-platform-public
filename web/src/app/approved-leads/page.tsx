"use client";

import { profileFetch } from "../profile-routing";

import Link from "../profile-link";
import { useEffect, useState } from "react";
import { changes, useReviewProgress, type Changeset } from "../review-progress";
import { ApprovalIcon } from "../approval-icon";

type Queue = { profile_id: string; items: { id: string; sponsor: string; program: string; changeset: Changeset }[] };
type LeadDetails = {
  score: number;
  priority: { level: string; reason: string; passage: string | null; sources: string[] };
  reasons: { criterion: string; points: number; maximum: number; reason: string; sources: string[] }[];
  evidence: { url: string; title: string; publisher: string; date: string | null; claims: { status?: string; summary?: string; match_basis?: string | null } }[];
};
const labels: Record<string, string> = {
  fit: "Specialty fit", upcoming_activity: "Clinical activity", program_funding: "Program funding",
  european_activity: "European activity", external_support_need: "External support need",
  evidence_quality: "Evidence quality", recency: "Recency",
};

function ApprovedLeadCard({ item, notes }: { item: Queue["items"][number]; notes: string[] }) {
  const [lead, setLead] = useState<LeadDetails | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);

  function loadDetails(open: boolean) {
    if (!open || lead || loading) return;
    setLoading(true);
    setError(false);
    profileFetch(`/api/backend/leads?lead_id=${encodeURIComponent(item.id)}`, { cache: "no-store" })
      .then(response => { if (!response.ok) throw new Error(); return response.json(); })
      .then((result: { items: LeadDetails[] }) => {
        if (!result.items.length) throw new Error();
        setLead(result.items[0]);
      })
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }

  return <details className="lead-details mt-3 rounded-lg border border-zinc-200 p-4 dark:border-zinc-800" onToggle={event => loadDetails(event.currentTarget.open)}>
    <summary className="lead-summary cursor-pointer">
      <span className="lead-summary-content">
        <span className="lead-summary-topline">
          <strong className="lead-summary-sponsor">{item.sponsor}</strong>
          <span className="lead-summary-metrics">
            <span className="lead-status" data-status={notes.length ? "pending" : "approved"}>{notes.length ? "Needs review again" : <><ApprovalIcon /> Approved</>}</span>
          </span>
        </span>
        <span className="lead-summary-program">{item.program}</span>
        <span className="lead-summary-hint">View details</span>
      </span>
    </summary>
    <div className="mt-3">
      {notes.length > 0 && <p className="mt-2 text-sm">Evidence changed since approval.</p>}
      {loading && <p role="status" className="mt-3 text-sm">Loading lead details…</p>}
      {error && <p role="alert" className="mt-3 text-sm">Could not load details. Close and reopen to try again.</p>}
      {lead && <>
        <p className="mt-4 text-sm font-semibold">{lead.priority.level.toUpperCase()} priority · {lead.score}/{lead.reasons.reduce((total, reason) => total + reason.maximum, 0)} score</p>
        <h2 className="mt-4 font-semibold">Priority explanation</h2>
        <p className="mt-2 text-sm">{lead.priority.reason}</p>
        {lead.priority.passage && <p className="mt-2 text-sm">Source passage: {lead.priority.passage}</p>}
        {lead.priority.sources.map((url, index) => <a key={url} className="mr-2 text-sm underline" href={url}>Priority source {index + 1}</a>)}
        <h2 className="mt-4 font-semibold">Score breakdown</h2>
        <ul className="my-2 space-y-2 text-sm">{lead.reasons.map(reason => <li key={reason.criterion}><strong>{labels[reason.criterion] ?? reason.criterion} · {reason.points}/{reason.maximum}</strong> · {reason.reason} {reason.sources.map((url, index) => <a key={url} className="ml-2 underline" href={url}>Evidence {index + 1}</a>)}</li>)}</ul>
        <h2 className="mt-4 font-semibold">Evidence timeline</h2>
        {lead.evidence.map(evidence => <article key={evidence.url} className="mt-2 border-t border-zinc-200 pt-2 text-sm dark:border-zinc-800">
          <p>{evidence.publisher}{evidence.date ? ` · ${evidence.date.slice(0, 10)}` : ""}</p>
          <a className="underline" href={evidence.url}>{evidence.title}</a>
          {evidence.claims.status && <p>Registry status: {evidence.claims.status.replaceAll("_", " ")}</p>}
          {evidence.claims.summary && <p>{evidence.claims.summary}</p>}
          {evidence.claims.match_basis && <p>{evidence.claims.match_basis}</p>}
        </article>)}
      </>}
    </div>
  </details>;
}

export default function ApprovedLeads() {
  const [queue, setQueue] = useState<Queue | null>(null);
  const [error, setError] = useState(false);
  const { decisions, storageError } = useReviewProgress(queue?.profile_id);
  useEffect(() => {
    const request = new AbortController();
    profileFetch("/api/backend/lead-review", { signal: request.signal, cache: "no-store" })
      .then(response => { if (!response.ok) throw new Error(); return response.json(); })
      .then(setQueue).catch(() => { if (!request.signal.aborted) setError(true); });
    return () => request.abort();
  }, []);
  const approved = (queue?.items ?? []).filter(item => decisions?.[item.id]?.status === "approved");
  return <main className="mx-auto w-full max-w-5xl px-4 py-8">
    <h1 className="text-3xl font-semibold">Approved leads</h1>
    <p className="mt-2 text-sm text-zinc-500">Leads you approved in this browser for the active profile.</p>
    {error && <p role="alert" className="mt-4">Could not load approved leads.</p>}
    {storageError && <p role="alert" className="mt-4">Review progress could not be read in this browser.</p>}
    {!error && (!queue || decisions === null) && <p role="status" className="mt-4">Loading approved leads…</p>}
    {queue && decisions !== null && <>
      <p className="mt-4 text-sm">{approved.length.toLocaleString()} approved leads</p>
      {approved.length === 0 && <p className="mt-3">No leads approved yet. Open <Link className="underline" href="/leads">Leads</Link> to approve a candidate.</p>}
      {approved.map(item => {
        const notes = changes(decisions[item.id].changeset, item.changeset);
        return <ApprovedLeadCard key={item.id} item={item} notes={notes} />;
      })}
    </>}
  </main>;
}
