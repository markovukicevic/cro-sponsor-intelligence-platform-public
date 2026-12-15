import Link from "../profile-link";

export const metadata = { title: "About | CRO Sponsor Intelligence Platform" };

export default function AboutPage() {
  return (
    <div className="mx-auto max-w-5xl px-6 py-12 sm:px-10 lg:px-12">
      <p className="text-xs font-bold uppercase tracking-[0.18em] text-[var(--accent)]">About the platform</p>
      <h1 className="mt-3 text-3xl font-semibold tracking-tight sm:text-4xl">Clinical research signals, in one place.</h1>
      <p className="mt-5 max-w-2xl text-base leading-8 text-zinc-600 dark:text-zinc-300">The platform brings together public studies, funding, company announcements, and tenders for review by a CRO team.</p>
      <div className="mt-10 grid gap-5 md:grid-cols-2">
        <section id="how-it-works" className="scroll-mt-8 rounded-2xl border border-zinc-200 bg-white p-7 dark:border-zinc-800 dark:bg-zinc-900">
          <h2 className="text-xl font-semibold">How it works</h2>
          <p className="mt-3 text-sm leading-7 text-zinc-600 dark:text-zinc-300">Scheduled or manual searches collect records from configured public sources. The platform connects evidence to sponsors and programs where there is enough information, then presents candidates for review.</p>
        </section>
        <section id="methodology" className="scroll-mt-8 rounded-2xl border border-zinc-200 bg-white p-7 dark:border-zinc-800 dark:bg-zinc-900">
          <h2 className="text-xl font-semibold">Methodology</h2>
          <p className="mt-3 text-sm leading-7 text-zinc-600 dark:text-zinc-300">Therapeutic profiles define search terms and relevance rules. Source links and recorded evidence let reviewers inspect each candidate, while review decisions are kept separately from collected facts.</p>
        </section>
      </div>
      <Link href="/sources" className="footer-link mt-8 inline-flex text-sm font-medium text-[var(--accent)]">Explore data sources →</Link>
    </div>
  );
}
