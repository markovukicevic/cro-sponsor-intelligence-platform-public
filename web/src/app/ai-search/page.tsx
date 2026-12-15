"use client";

import { profileFetch } from "../profile-routing";

import Link from "../profile-link";
import { useEffect, useLayoutEffect, useRef, useState } from "react";

type Plan = { kind: string; source_key: string | null; terms: string[]; sponsor: string | null; country: string | null;
  study_status: string | null; funding_only: boolean; study_only: boolean; date_from: string | null;
  date_to: string | null; unsupported: string | null };
type Result = { profile_id: string; plan: Plan; total: number; offset: number; limit: number; summary: string;
  items: { id: string; title: string; source: string; url: string; date: string | null; date_basis: string | null; sponsor: string | null;
    program: string | null; kind: string; status: string; match_reason: string; record_url: string | null }[] };

export default function AiSearchPage() {
  const [question, setQuestion] = useState("");
  const [submitted, setSubmitted] = useState("");
  const [result, setResult] = useState<Result | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [refine, setRefine] = useState(false);
  const [placeholder, setPlaceholder] = useState("Ask about studies and funding in this profile");
  const questionRef = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    const controller = new AbortController();
    profileFetch("/api/backend/profile", { signal: controller.signal, cache: "no-store" })
      .then(response => { if (!response.ok) throw new Error("Could not load profile"); return response.json(); })
      .then((profile: { name?: string; market?: { indications?: string[] } }) => {
        const topic = profile.market?.indications?.[0]?.trim() || profile.name?.trim();
        if (topic && !controller.signal.aborted) setPlaceholder(`Show studies and funding for ${topic}`);
      })
      .catch(() => { /* Keep the neutral placeholder if profile details are unavailable. */ });
    return () => controller.abort();
  }, []);
  useLayoutEffect(() => {
    const field = questionRef.current;
    if (!field) return;
    field.style.height = "auto";
    field.style.height = `${Math.max(field.scrollHeight, 64)}px`;
  }, [question]);
  async function search(offset = 0, page = false) {
    const text = page ? submitted : question.trim();
    if (text.length < 2) { setError("Enter a question with at least two characters."); return; }
    setLoading(true); setError("");
    try {
      const response = await profileFetch("/api/backend/ai-search", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: text, offset, limit: 10,
          ...(page && result ? { plan: result.plan } : refine && result ? { previous_question: submitted, previous_plan: result.plan } : {}) }) });
      if (!response.ok) { const data = await response.json().catch(() => ({})); throw new Error(data.detail || "Search failed. Please try again."); }
      const next = await response.json() as Result;
      setResult(next); setSubmitted(text);
    } catch (e) { setError(e instanceof Error ? e.message : "Search failed. Please try again."); }
    finally { setLoading(false); }
  }
  function clear() { setResult(null); setSubmitted(""); setQuestion(""); setError(""); setRefine(false); }
  const filters = result ? Object.entries(result.plan).filter(([key, value]) => key !== "unsupported" && value !== null && value !== false && !(Array.isArray(value) && !value.length)).map(([key, value]) => `${key.replaceAll("_", " ")}: ${Array.isArray(value) ? value.join(", ") : String(value)}`) : [];
  return <main className="mx-auto w-full max-w-5xl px-4 py-8">
    <h1 className="text-3xl font-semibold">AI Search</h1>
    <p className="mt-2 text-sm text-zinc-500">Ask about records already collected for the active profile. This does not search the live web or change your data.</p>
    <form className="my-5" onSubmit={event => { event.preventDefault(); void search(); }}>
      <label htmlFor="ai-question" className="block text-sm font-medium">Your question</label>
      <div className="radiant-input-wrapper mb-10 mt-8">
        <div className="radiant-input-border" aria-hidden="true" />
        <textarea ref={questionRef} id="ai-question" maxLength={600} rows={1} value={question} onChange={event => setQuestion(event.target.value)} placeholder={placeholder} className="radiant-input-field" />
      </div>
      <div className="mt-3 flex gap-2"><button className="dashboard-search rounded border border-transparent px-4 py-2 font-medium transition-colors disabled:opacity-50" disabled={loading} type="submit">{loading ? "Searching…" : "Search"}</button><button className="lead-action px-4 py-2" type="button" onClick={clear} disabled={loading}>New search</button></div>
      {result && <label className="mt-3 flex items-center gap-2 text-sm"><input type="checkbox" checked={refine} onChange={event => setRefine(event.target.checked)} /> Refine previous search</label>}
      {result && <p className="mt-2 text-xs text-zinc-500">Each question starts a new search unless you select Refine previous search.</p>}
    </form>
    {error && <p role="alert" className="my-3 text-red-700">{error}</p>}
    {loading && <p role="status">Searching collected records…</p>}
    {result && <section aria-label="Search results">
      <h2 className="text-xl font-semibold">Results</h2>
      <p className="mt-2 text-sm">{result.summary}</p>
      {result.plan.unsupported && <p className="mt-2 rounded border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950" role="status">{result.plan.unsupported}</p>}
      <p className="mt-2 text-xs text-zinc-500">Active profile: {result.profile_id} · Interpreted filters: {filters.join(" · ") || "All collected records"}</p>
      {result.plan.country && <p className="mt-1 text-xs text-zinc-500">Sponsor country may be an unverified estimate; it does not indicate study location.</p>}
      <div className="mt-4 space-y-3">{result.items.map(item => <article key={item.id} className="rounded-lg border p-4">
        <p className="text-xs text-zinc-500">{item.kind.replaceAll("_", " ")} · {item.status} · {item.date ? `${item.date.slice(0, 10)}${item.date_basis === "publisher_url" ? " (date from publisher URL)" : ""}` : "Date unknown"}</p>
        <a className="mt-1 block font-semibold underline" href={item.url} target="_blank" rel="noopener noreferrer">{item.title}</a>
        <p className="mt-1 text-sm">{item.source}{item.sponsor ? ` · ${item.sponsor}` : " · Unlinked record"}</p>
        {item.program && <p className="mt-1 text-sm">Program: {item.program}</p>}
        <p className="mt-1 text-xs text-zinc-500">{item.match_reason}</p>
        {item.record_url && <Link className="mt-2 inline-block text-sm underline" href={item.record_url}>Open in app</Link>}
      </article>)}</div>
      {result.total > result.limit && <nav aria-label="Search results pages" className="mt-5 flex items-center gap-3"><button className="rounded border px-3 py-2" disabled={loading || result.offset === 0} onClick={() => void search(Math.max(0, result.offset - result.limit), true)}>Previous</button><span className="text-sm">{result.offset + 1}–{Math.min(result.offset + result.limit, result.total)} of {result.total}</span><button className="rounded border px-3 py-2" disabled={loading || result.offset + result.limit >= result.total} onClick={() => void search(result.offset + result.limit, true)}>Next</button></nav>}
    </section>}
  </main>;
}
