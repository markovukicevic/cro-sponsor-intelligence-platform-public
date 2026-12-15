"use client";

import { profileFetch } from "./profile-routing";

import { useEffect, useState } from "react";
import Link from "./profile-link";
import { changes, useReviewProgress, type Changeset, type ReviewStatus } from "./review-progress";
import { activity, type Activity, type Period } from "./activity-period";

type Eligibility = { status: "review_buyer_fit" | "needs_validation" | "outside_scope"; reasons: string[] } | null;
const eligibilityLabel = { review_buyer_fit: "Buyer fit to review", needs_validation: "Buyer fit needs validation", outside_scope: "Outside buyer scope" };
type Queue = { profile_id: string; items: ({ id: string; sponsor: string; program: string; changeset: Changeset; eligibility: Eligibility; evidence: { title: string; url: string; publisher: string; date: string | null }[] } & Activity)[] };
const PAGE = 15;
type PendingRecord = Activity & { id: string; publisher: string; title: string; url: string; published_at: string | null; summary: string; source_key: string };
const recordKey = (id: string) => `record:${id}`;
function recordSnapshot(record: PendingRecord): Changeset {
  return { [record.url]: { title: record.title, details: { Summary: record.summary || "", Publisher: record.publisher, Published: record.published_at || "" } } };
}

export default function LeadReviewQueue({ revision, period, records, onRecordAction, busy, recordError, confirmedLead }: { revision: number; period: Period; records: PendingRecord[] | null; onRecordAction: (id: string, action: "confirm" | "dismiss") => Promise<string | null>; busy: string | null; recordError: boolean; confirmedLead: string | null }) {
  const [queue, setQueue] = useState<Queue | null>(null);
  const [error, setError] = useState(false);
  const [showSaved, setShowSaved] = useState(false);
  const [buyerView, setBuyerView] = useState<"all" | "review_buyer_fit" | "needs_validation" | "outside_scope">("all");
  const [page, setPage] = useState(0);
  const [approvalError, setApprovalError] = useState(false);
  const { decisions, save, storageError } = useReviewProgress(queue?.profile_id);
  async function confirmAndApprove(id: string) {
    setApprovalError(false);
    const leadId = await onRecordAction(id, "confirm");
    if (!leadId) { setApprovalError(true); return; }
    try {
      const response = await profileFetch(`/api/backend/leads?lead_id=${encodeURIComponent(leadId)}`, { cache: "no-store" });
      if (!response.ok) throw new Error();
      const result = await response.json();
      if (!result.items?.[0]) throw new Error();
      save(leadId, "approved", result.items[0].changeset);
    } catch { setApprovalError(true); }
  }
  useEffect(() => {
    const request = new AbortController();
    profileFetch("/api/backend/lead-review", { signal: request.signal, cache: "no-store" })
      .then((response) => {
        if (!response.ok) throw new Error();
        return response.json();
      })
      .then((data: Queue) => { setQueue(data); setError(false); })
      .catch(() => { if (!request.signal.aborted) setError(true); });
    return () => request.abort();
  }, [revision]);

  const items = (queue?.items ?? []).map((item) => {
    const previous = decisions?.[item.id];
    const notes = previous ? changes(previous.changeset, item.changeset) : [];
    return { ...item, notes, status: notes.length ? undefined : previous?.status };
  });
  const pending = items.filter((item) => !item.status);
  const saved = items.filter((item) => item.status === "saved");
  const candidates = (showSaved ? saved : pending).filter(item => activity(item, period) && (buyerView === "all" || item.eligibility?.status === buyerView));
  const recordItems = (records ?? []).map(record => {
    const previous = decisions?.[recordKey(record.id)];
    const notes = previous ? changes(previous.changeset, recordSnapshot(record)) : [];
    return { ...record, notes, isSaved: previous?.status === "saved" && notes.length === 0 };
  });
  const savedRecords = recordItems.filter(item => item.isSaved);
  const waitingRecords = recordItems.filter(item => !item.isSaved);
  const unlinked = (showSaved ? savedRecords : waitingRecords).filter(item => activity(item, period));
  const visible = [...unlinked.map(record => ({ kind: "record" as const, record })), ...candidates.map(candidate => ({ kind: "candidate" as const, candidate }))];
  const lastPage = Math.max(0, Math.ceil(visible.length / PAGE) - 1);
  const currentPage = Math.min(page, lastPage);

  return (
    <section id="candidates-to-review" className="mt-6 scroll-mt-5 rounded-lg border border-blue-200 bg-white/70 p-5 dark:border-blue-900 dark:bg-zinc-950/60">
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight">Candidates to review</h2>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-zinc-600 dark:text-zinc-400">Review candidates and source records. Unlinked records need a verified association before they become lead evidence.</p>
        </div>
        <Link href="/approved-leads" className="inline-flex min-h-11 items-center text-sm font-medium text-[var(--accent)] underline underline-offset-4">View approved leads</Link>
      </div>
      {queue?.profile_id === "diabetes" && <label className="mt-3 flex max-w-xs flex-col gap-1 text-sm">Buyer fit<select className="min-h-11 rounded-md border border-zinc-300 bg-white px-3 dark:border-zinc-700 dark:bg-zinc-900" value={buyerView} onChange={event => { setBuyerView(event.target.value as typeof buyerView); setPage(0); }}><option value="all">All candidates</option><option value="review_buyer_fit">Buyer fit to review</option><option value="needs_validation">Needs validation</option><option value="outside_scope">Outside buyer scope</option></select></label>}
      {error && <p role="alert">Could not load candidates.</p>}
      {recordError && <p role="alert">Could not load or update source records.</p>}
      {approvalError && <p role="alert">Could not approve this record. If it was confirmed, open its lead and approve it there.</p>}
      {confirmedLead && <p role="status">Record confirmed. <Link className="underline" href={`/leads?lead=${confirmedLead}`}>Open linked lead</Link></p>}
      {storageError && <p role="alert">Review progress could not be read from this browser.</p>}
      {!error && (!queue || decisions === null) && <p role="status">Loading candidates…</p>}
      {queue && decisions !== null && (
        <>
          {queue.profile_id === "diabetes" && <p className="mt-2 text-sm">{pending.filter(item => item.eligibility?.status === "review_buyer_fit").length} buyer fit to review · {pending.filter(item => item.eligibility?.status === "needs_validation").length} need validation · {pending.filter(item => item.eligibility?.status === "outside_scope").length} outside buyer scope</p>}
          <p className="mt-4 text-sm leading-[1.5625rem]"><strong className="font-semibold text-[var(--accent)]">{visible.length} in selected period</strong> · {pending.length} candidates and {waitingRecords.length} records waiting in total · {saved.length + savedRecords.length} saved for later</p>
          <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2 text-sm">
            {candidates[0] && <Link className="underline" href={`/leads?lead=${candidates[0].id}`}>Resume candidate review</Link>}
            <button type="button" className="underline" onClick={() => { setShowSaved(!showSaved); setPage(0); }}>
              {showSaved ? "Show waiting items" : "Show saved items"}
            </button>
          </div>
          {visible.slice(currentPage * PAGE, (currentPage + 1) * PAGE).map((item) => item.kind === "record" ? (
            <article key={`record-${item.record.id}`} className="mt-3 border-t pt-3 text-sm leading-[1.5625rem]">
              <p><strong>{item.record.source_key === "ted" ? "Tender" : "Unlinked record"}</strong> · {item.record.publisher} · {activity(item.record, period)}{item.record.published_at && <> · {item.record.published_at.slice(0, 10)}</>}</p>
              <a className="underline" href={item.record.url}>{item.record.title}</a>
              {item.record.summary && <p>{item.record.summary}</p>}
              {item.record.notes.map(note => <p key={note} className="text-zinc-500">{note}</p>)}
              <div className="mt-2 flex flex-wrap gap-3"><button className="review-action review-action-yellow" disabled={busy !== null} onClick={() => void onRecordAction(item.record.id, "confirm")}>{item.record.source_key === "ted" ? "Confirm tender" : "Confirm and review lead"}</button>{item.record.source_key !== "ted" && <button className="review-action review-action-green" disabled={busy !== null || decisions === null} onClick={() => void confirmAndApprove(item.record.id)}>Confirm and approve lead</button>}{!item.record.isSaved && <button className="review-action review-action-blue" disabled={decisions === null} onClick={() => save(recordKey(item.record.id), "saved", recordSnapshot(item.record))}>Save for later</button>}<button className="review-action review-action-red" disabled={busy !== null} onClick={() => void onRecordAction(item.record.id, "dismiss")}>Dismiss record</button></div>
            </article>
          ) : (
            <article key={`candidate-${item.candidate.id}`} className="mt-3 border-t pt-3 text-sm leading-[1.5625rem]">
              <p><strong>Linked record</strong> · Candidate with linked evidence</p>
              <Link className="underline" href={`/leads?lead=${item.candidate.id}`}>{item.candidate.sponsor} · {item.candidate.program}</Link>
              <span> · {activity(item.candidate, period)}</span>
              {item.candidate.eligibility && <p><strong>{eligibilityLabel[item.candidate.eligibility.status]}</strong> · {item.candidate.eligibility.reasons.join(" ")}</p>}
              {item.candidate.evidence.map(evidence => <p key={evidence.url}>{evidence.publisher}{evidence.date && <> · {evidence.date.slice(0, 10)}</>} · <a href={evidence.url} className="underline">{evidence.title}</a></p>)}
              {item.candidate.notes.map((note) => <p key={note} className="text-zinc-500">{note}</p>)}
              <div className="mt-2 flex flex-wrap gap-3">{([["approved", "Approve"], ["saved", "Save for later"], ["dismissed", "Dismiss"]] as [ReviewStatus, string][]).map(([status, label]) => <button key={status} className={`review-action ${status === "approved" ? "review-action-green" : status === "saved" ? "review-action-blue" : "review-action-red"}`} onClick={() => save(item.candidate.id, status, item.candidate.changeset)}>{label}</button>)}</div>
            </article>
          ))}
          {lastPage > 0 && <div className="pagination mt-5">
            <button type="button" disabled={currentPage === 0} onClick={() => setPage(currentPage - 1)}>Previous</button>
            <span>Page {currentPage + 1} of {lastPage + 1}</span>
            <button type="button" disabled={currentPage === lastPage} onClick={() => setPage(currentPage + 1)}>Next</button>
          </div>}
        </>
      )}
    </section>
  );
}
