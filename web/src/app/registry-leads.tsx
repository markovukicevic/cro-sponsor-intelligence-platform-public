"use client";

import { profileFetch } from "./profile-routing";

import { useEffect, useState } from "react";
import LeadReviewQueue from "./lead-review-queue";
import DashboardSectionHeading from "./dashboard-section-heading";
import Link from "./profile-link";
import { usePathname } from "next/navigation";
import { profileFromPath } from "./profile-routing";
import { activity, type Activity, type Period } from "./activity-period";

type ReviewedPublication = {
  sponsor: string; program: string; title: string; url: string;
  published_at: string | null; summary: string; study_id: string | null;
  source_key: string;
};

type PendingPublication = Activity & {
  id: string; publisher: string; title: string; url: string;
  published_at: string | null; summary: string;
  source_key: string;
};

type RegistryLead = Activity & {
  id: string;
  sponsor: string;
  title: string;
  url: string;
  processed_at: string;
  published_at: string | null;
  announcements: {
    title: string;
    url: string;
    publisher: string;
    published_at: string | null;
    summary: string | null;
  }[];
  study: { status: string | null; phase: string | null; countries: string[] };
};

export default function RegistryLeads({ period }: { period: Period }) {
  const diabetes = profileFromPath(usePathname()) === "diabetes";
  const [confirmedLead, setConfirmedLead] = useState<string | null>(null);
  const [tenders, setTenders] = useState<{ id: string; title: string; url: string; summary: string }[] | null>(null);
  const [pending, setPending] = useState<PendingPublication[] | null>(null);
  const [reviewError, setReviewError] = useState(false);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [revision, setRevision] = useState(0);
  const [publications, setPublications] = useState<ReviewedPublication[] | null>(null);
  const [leads, setLeads] = useState<RegistryLead[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const request = new AbortController();
    profileFetch("/api/backend/reviewed-tenders", { signal: request.signal })
      .then((response) => {
        if (!response.ok) throw new Error();
        return response.json();
      })
      .then(setTenders)
      .catch(() => {
        if (!request.signal.aborted) setTenders(null);
      });
    profileFetch("/api/backend/company-review", { signal: request.signal })
      .then((response) => {
        if (!response.ok) throw new Error();
        return response.json();
      })
      .then(setPending)
      .catch(() => {
        if (!request.signal.aborted) setReviewError(true);
      });
    profileFetch("/api/backend/reviewed-discovery", { signal: request.signal })
      .then((response) => {
        if (!response.ok) throw new Error("Could not load reviewed publications");
        return response.json();
      })
      .then(setPublications)
      .catch(() => {
        if (!request.signal.aborted) setPublications(null);
      });
    profileFetch("/api/backend/registry-leads", { signal: request.signal })
      .then((response) => {
        if (!response.ok) throw new Error("Cannot load registry leads");
        return response.json();
      })
      .then(setLeads)
      .catch(() => {
        if (!request.signal.aborted) setFailed(true);
      });
    return () => request.abort();
  }, [revision]);

  async function recordAction(id: string, action: "confirm" | "dismiss") {
    setConfirming(id);
    setReviewError(false);
    try {
      const response = await profileFetch(`/api/backend/company-review/${id}/${action}`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: "{}",
      });
      if (!response.ok) throw new Error();
      const confirmed = (await response.json()) as { lead_id: string | null };
      setConfirmedLead(confirmed.lead_id ?? null);
      setPending((items) => items?.filter((item) => item.id !== id) ?? null);
      setRevision((value) => value + 1);
      window.dispatchEvent(new Event("cro-leads-changed"));
      return confirmed.lead_id ?? null;
    } catch {
      setReviewError(true);
      return null;
    } finally {
      setConfirming(null);
    }
  }

  return (
    <>
    <p className="mt-3 text-xs text-zinc-500">New and updated refer to changes observed by this app. Historical records without observation dates appear under All available.</p>
    <LeadReviewQueue revision={revision} period={period} records={pending} onRecordAction={recordAction} busy={confirming} recordError={reviewError} confirmedLead={confirmedLead} />
    <section id="reviewed-company-announcements" className="mt-6 rounded-lg border border-zinc-200 p-5 dark:border-zinc-800">
      <DashboardSectionHeading icon="companies">Reviewed company announcements</DashboardSectionHeading>
      {publications === null && <p className="mt-2 text-sm">Reviewed publications are currently unavailable.</p>}
      {publications?.filter((item) => item.source_key === "company_news").length === 0 && <p className="mt-2 text-sm">No reviewed publications yet.</p>}
      {publications?.filter((item) => item.source_key === "company_news").map((item) => (
        <article key={item.url} className="mt-3 border-t border-zinc-200 pt-3 text-sm leading-[1.8] dark:border-zinc-800">
          <p className="text-xs text-zinc-500">{item.sponsor}{item.published_at && <> · {item.published_at.slice(0, 10)}</>}</p>
          <a className="font-medium underline" href={item.url}>{item.title}</a>
          <p>{item.summary}</p>
          {item.study_id
            ? <a className="underline" href={`https://clinicaltrials.gov/study/${item.study_id}`}>{item.study_id}</a>
            : <p className="text-xs text-zinc-500">Program: {item.program} · Registry match pending</p>}
        </article>
      ))}
    </section>
    <section id="reviewed-funding" className="mt-6 rounded-lg border border-zinc-200 p-5 dark:border-zinc-800">
      <DashboardSectionHeading icon="funding">Reviewed funding</DashboardSectionHeading>
      {publications?.filter((item) => item.source_key === "eib" || item.source_key === "cordis").length === 0 && <p className="mt-2 text-sm">No funding records confirmed yet.</p>}
      {publications?.filter((item) => item.source_key === "eib" || item.source_key === "cordis").map((item) => (
        <article key={item.url} className="mt-3 border-t border-zinc-200 pt-3 text-sm leading-[1.8] dark:border-zinc-800">
          <a className="font-medium underline" href={item.url}>{item.title}</a>
          <p>{item.summary}</p>
        </article>
      ))}
    </section>
    <section id="reviewed-ted-notices" className="mt-6 rounded-lg border border-zinc-200 p-5 dark:border-zinc-800">
      <h2 className="text-2xl font-semibold">Reviewed TED notices</h2>
      <p className="mt-1 text-sm text-zinc-500">Public tender notices from the EU’s Tenders Electronic Daily that were checked and confirmed during review.</p>
      {tenders === null && <p className="mt-2 text-sm">Reviewed tender notices are currently unavailable.</p>}
      {tenders?.length === 0 && <p className="mt-2 text-sm">No tender notices confirmed yet.</p>}
      {tenders?.map((tender) => (
        <article key={tender.id} className="mt-3 border-t border-zinc-200 pt-3 text-sm dark:border-zinc-800">
          <a className="font-medium underline" href={tender.url}>{tender.title}</a>
          <p>{tender.summary}</p>
        </article>
      ))}
    </section>
    <section id="clinicaltrials-candidates" className="mt-6 rounded-lg border border-zinc-200 p-5 dark:border-zinc-800">
      <DashboardSectionHeading icon="trials">ClinicalTrials.gov candidates</DashboardSectionHeading>
      <p className="mt-1 text-sm text-zinc-500">Registry matches for review. A listing does not establish a need for CRO services.</p>
      {failed && <p role="status" className="mt-4 text-sm">Could not load registry records.</p>}
      {!failed && leads === null && <p role="status" className="mt-4 text-sm">Loading registry records…</p>}
      {leads?.length === 0 && <p className="mt-4 text-sm">No registry records imported yet.</p>}
      {leads && leads.length > 0 && leads.filter(lead => activity(lead, period)).length === 0 && <p className="mt-4 text-sm">No registry records in this period. Select All available to see records with unknown observation dates.</p>}
      {diabetes && leads && leads.filter(lead => activity(lead, period)).length > 5 && <p className="mt-3 text-sm text-zinc-500">Showing 5 of {leads.filter(lead => activity(lead, period)).length} registry candidates for this period. <Link className="underline" href="/leads">Review ranked leads →</Link></p>}
      {leads?.filter(lead => activity(lead, period)).slice(0, diabetes ? 5 : undefined).map((lead) => (
        <details key={lead.id} className="mt-3 rounded border border-zinc-200 p-3 dark:border-zinc-800">
          <summary className="cursor-pointer text-sm">
            {lead.sponsor} · {lead.title} · {activity(lead, period)}
            {lead.announcements.length > 0 && <span className="ml-2 text-xs text-zinc-500">Company update</span>}
          </summary>
          <div className="mt-2 space-y-1 text-sm">
            <p>{[lead.study.status, lead.study.phase, ...lead.study.countries].filter(Boolean).join(" · ")}</p>
            <p>Processed <time dateTime={lead.processed_at}>{lead.processed_at.slice(0, 10)} UTC</time></p>
            {lead.published_at && <p>Registry first posted <time dateTime={lead.published_at}>{lead.published_at.slice(0, 10)}</time></p>}
            <a className="underline" href={lead.url}>Original ClinicalTrials.gov study</a>
            {lead.announcements.map((announcement) => (
              <article key={announcement.url} className="mt-4 border-t border-zinc-200 pt-3 dark:border-zinc-800">
                <p className="text-xs text-zinc-500">
                  {announcement.publisher}
                  {announcement.published_at && <> · <time dateTime={announcement.published_at}>{announcement.published_at.slice(0, 10)}</time></>}
                </p>
                <a className="font-medium underline" href={announcement.url}>{announcement.title}</a>
                <p className="mt-1">{announcement.summary}</p>
              </article>
            ))}
          </div>
        </details>
      ))}
    </section>
    </>
  );
}
