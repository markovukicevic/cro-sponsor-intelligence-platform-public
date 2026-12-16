"use client";

import { profileFetch } from "./profile-routing";

import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import Link from "./profile-link";
import { usePathname } from "next/navigation";
import { profileFromPath, profilePath, type ProfileId } from "./profile-routing";
import { Icon, type IconName } from "./dashboard-icon";
import { useReviewProgress } from "./review-progress";
import { activity, type Activity, type Period } from "./activity-period";
import { PeriodContext } from "./period-context";
import { activeProfileIcons } from "./profile-icons";
import { Radar } from "lucide-react";

const navigation: { label: string; icon: IconName; href?: string }[] = [
  { label: "Dashboard", icon: "dashboard", href: "/" },
  { label: "AI Search", icon: "leads", href: "/ai-search" },
  { label: "Leads", icon: "leads", href: "/leads" },
  { label: "Approved leads", icon: "leads", href: "/approved-leads" },
  { label: "Companies", icon: "companies", href: "/companies" },
  { label: "Company Atlas", icon: "companies", href: "/company-atlas" },
  { label: "Clinical Trials", icon: "trials", href: "/clinical-trials" },
  { label: "Business Signals", icon: "signals", href: "/business-signals" },
  { label: "Funding", icon: "funding", href: "/funding" },
  { label: "Tenders", icon: "tenders", href: "/tenders" },
  { label: "Sources", icon: "sources", href: "/sources" },
  { label: "Search History", icon: "history", href: "/search-history" },
];

const dashboardSections = [
  { label: "Latest search", id: "latest-search" },
  { label: "Candidates to review", id: "candidates-to-review" },
  { label: "Reviewed company announcements", id: "reviewed-company-announcements" },
  { label: "Reviewed funding", id: "reviewed-funding" },
  { label: "Reviewed TED notices", id: "reviewed-ted-notices" },
  { label: "ClinicalTrials.gov candidates", id: "clinicaltrials-candidates" },
];

type BackgroundPhoto = { imageUrl: string; photoUrl: string; photographer: string; photographerUrl: string };
const profilePhotos: Record<ProfileId, { storageKey: string; endpoint: string; fallback: BackgroundPhoto }> = {
  cardiovascular: {
    storageKey: "cro-cardiology-background-v1",
    endpoint: "/api/cardiology-photo",
    fallback: {
      imageUrl: "https://images.unsplash.com/photo-1707722716121-4bc9517479f4?w=1200&q=75&auto=format&fit=crop",
      photoUrl: "https://unsplash.com/photos/a-red-heart-sitting-on-top-of-a-stethoscope-MLvhhSdbqKk",
      photographer: "Marek Studzinski",
      photographerUrl: "https://unsplash.com/@jccards",
    },
  },
  diabetes: {
    storageKey: "cro-diabetes-background-v1",
    endpoint: "/api/diabetes-photo",
    fallback: {
      imageUrl: "https://images.unsplash.com/photo-1684156486280-ff59f07fc5bb?w=1200&q=75&auto=format&fit=crop",
      photoUrl: "https://unsplash.com/photos/a-person-blood-sugar-testing-using-a-gluco-meter-O9Ygl6vmWhk",
      photographer: "Sweet Life",
      photographerUrl: "https://unsplash.com/@sweetlifediabetes",
    },
  },
};

export default function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const profile = profileFromPath(pathname);
  const sectionPath = profile && pathname.startsWith(`/${profile}`) ? pathname.slice(profile.length + 1) || "/" : pathname;
  const [mobileOpen, setMobileOpen] = useState(false);
  const [dashboardExpanded, setDashboardExpanded] = useState(false);
  const [period, setPeriod] = useState<Period>("7");
  const [backgroundPhoto, setBackgroundPhoto] = useState<{ profile: ProfileId; photo: BackgroundPhoto } | null>(null);
  const [currentYear, setCurrentYear] = useState<number | null>(null);
  const [profileName, setProfileName] = useState<string | null>();
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const profileMenuRef = useRef<HTMLDivElement>(null);
  const profileButtonRef = useRef<HTMLButtonElement>(null);
  const mobileMenuRef = useRef<HTMLElement>(null);
  const mobileMenuButtonRef = useRef<HTMLButtonElement>(null);
  const [queue, setQueue] = useState<{ profile_id: string; items: ({ id: string } & Activity)[] } | null>(null);
  const leadCount = queue?.items.filter((item) => activity(item, period) !== null).length ?? null;
  const { decisions, storageError } = useReviewProgress(queue?.profile_id);
  const approvedCount = queue && decisions && !storageError ? queue.items.filter((item) => decisions[item.id]?.status === "approved").length : null;

  useEffect(() => {
    queueMicrotask(() => setCurrentYear(new Date().getFullYear()));
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    async function readProfile() {
      try {
        const response = await profileFetch("/api/backend/profile", { signal: controller.signal, cache: "no-store" });
        if (!response.ok) throw new Error("Profile request failed");
        const profile = await response.json() as { name?: string };
        if (!controller.signal.aborted) setProfileName(profile.name?.trim() || null);
      } catch {
        if (!controller.signal.aborted) setProfileName(null);
      }
    }
    void readProfile();
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!profile) return;
    const currentProfile = profile;
    const { storageKey, endpoint, fallback } = profilePhotos[currentProfile];
    let active = true;

    let previous: { photo: BackgroundPhoto; views: number } | null = null;
    try {
      const saved = window.localStorage.getItem(storageKey);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (typeof parsed.views === "number" && typeof parsed.photo?.imageUrl === "string" && typeof parsed.photo?.photoUrl === "string" && typeof parsed.photo?.photographer === "string" && typeof parsed.photo?.photographerUrl === "string") {
          previous = parsed;
          queueMicrotask(() => { if (active) setBackgroundPhoto({ profile: currentProfile, photo: parsed.photo }); });
        }
      }
    } catch { /* The fallback photo remains available when storage is blocked. */ }

    if (previous && previous.views < 10) {
      try { window.localStorage.setItem(storageKey, JSON.stringify({ photo: previous.photo, views: previous.views + 1 })); } catch { /* Keep the current photo. */ }
      return () => { active = false; };
    }

    async function refreshPhoto() {
      let photo = previous?.photo ?? fallback;
      try {
        const response = await fetch(endpoint, { cache: "no-store" });
        if (!response.ok) throw new Error("Photo request failed");
        photo = await response.json() as BackgroundPhoto;
      } catch { /* Use the last photo or this profile's fallback. */ }
      if (!active) return;
      setBackgroundPhoto({ profile: currentProfile, photo });
      try { window.localStorage.setItem(storageKey, JSON.stringify({ photo, views: 1 })); } catch { /* Keep the photo in memory. */ }
    }
    void refreshPhoto();
    return () => { active = false; };
  }, [profile]);

  useEffect(() => {
    let active = true;
    let version = 0;
    async function refresh() {
      const requestVersion = ++version;
      try {
        const response = await profileFetch("/api/backend/lead-review", { cache: "no-store" });
        if (!response.ok) throw new Error();
        const data = await response.json();
        if (active && requestVersion === version) setQueue(data);
      } catch {
        if (active && requestVersion === version) setQueue(null);
      }
    }
    void refresh();
    const timer = window.setInterval(refresh, 60000);
    window.addEventListener("cro-leads-changed", refresh);
    window.addEventListener("focus", refresh);
    return () => { active = false; window.clearInterval(timer); window.removeEventListener("cro-leads-changed", refresh); window.removeEventListener("focus", refresh); };
  }, []);
  const onNavigate = () => setMobileOpen(false);
  const switchProfile = (next: ProfileId) => {
    setProfileMenuOpen(false);
    if (!profile || next === profile) return;
    window.location.assign(profilePath(next, sectionPath) + window.location.search + window.location.hash);
  };

  useEffect(() => {
    if (!profileMenuOpen) return;
    const closeOnOutsideClick = (event: PointerEvent) => {
      if (!profileMenuRef.current?.contains(event.target as Node)) setProfileMenuOpen(false);
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") { event.stopPropagation(); setProfileMenuOpen(false); profileButtonRef.current?.focus(); }
    };
    document.addEventListener("pointerdown", closeOnOutsideClick);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("pointerdown", closeOnOutsideClick);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [profileMenuOpen]);

  useEffect(() => {
    if (!mobileOpen) return;
    const menu = mobileMenuRef.current;
    const trigger = mobileMenuButtonRef.current;
    const focusable = () => Array.from(menu?.querySelectorAll<HTMLElement>('a[href], button:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])') ?? []).filter(element => element.getClientRects().length > 0);
    focusable()[0]?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && profileButtonRef.current?.getAttribute("aria-expanded") !== "true") { event.preventDefault(); setMobileOpen(false); }
      if (event.key !== "Tab") return;
      const items = focusable();
      if (!items.length) return;
      const first = items[0], last = items[items.length - 1];
      if (event.shiftKey && (document.activeElement === first || !menu?.contains(document.activeElement))) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && (document.activeElement === last || !menu?.contains(document.activeElement))) { event.preventDefault(); first.focus(); }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => { document.removeEventListener("keydown", onKeyDown); if (trigger?.isConnected && trigger.getClientRects().length) trigger.focus(); };
  }, [mobileOpen]);

  const selectedProfile = profile ?? "cardiovascular";
  const SelectedProfileIcon = activeProfileIcons[selectedProfile];

  return (
    <PeriodContext.Provider value={{ period, setPeriod }}><div className="min-h-screen bg-zinc-50 text-zinc-950 dark:bg-[#0a0a0a] dark:text-zinc-50">
      {mobileOpen && (
        <button
          className="fixed inset-0 z-30 bg-black/30 lg:hidden"
          aria-label="Close navigation"
          onClick={onNavigate}
        />
      )}
      <aside
        ref={mobileMenuRef}
        className={`${mobileOpen ? "flex" : "hidden"} sidebar-gradient fixed inset-y-0 left-0 z-40 w-64 flex-col border-r border-zinc-200 dark:border-zinc-800 lg:flex`}
      >
        <div className="px-6 pb-7 pt-7">
          <Link href="/" onClick={onNavigate} aria-label="CRO Sponsor Intelligence home" className="brand-mark flex items-center gap-3 rounded-md focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[var(--accent)]">
            <Radar aria-hidden="true" size={40} strokeWidth={1.8} className="brand-radar shrink-0" stroke="url(#brand-radar-gradient)">
              <defs><linearGradient id="brand-radar-gradient" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stopColor="var(--brand-gradient-start)" /><stop offset="100%" stopColor="var(--brand-gradient-end)" /></linearGradient></defs>
            </Radar>
            <div>
              <div className="text-sm font-semibold tracking-[0.12em]">CRO</div>
              <div className="mt-1 text-[10px] font-medium tracking-[0.16em] text-zinc-500">SPONSOR <span className="brand-gradient-text">INTELLIGENCE</span></div>
            </div>
          </Link>
          <div className="mt-7 border-t border-zinc-200 pt-5 dark:border-zinc-800">
            <div className="text-[10px] font-semibold uppercase tracking-[0.14em] text-zinc-500 dark:text-zinc-400">Active profile</div>
            <div className="mt-1 text-sm font-medium text-zinc-900 dark:text-zinc-100" aria-live="polite">
              {profileName === undefined ? "Loading profile…" : profileName ?? "Profile unavailable"}
            </div>
            <div className="mt-7 text-[10px] font-semibold uppercase tracking-[0.14em] text-zinc-500 dark:text-zinc-400">Switch profile</div>
            <div ref={profileMenuRef} className="relative mt-1">
              <button ref={profileButtonRef} type="button" aria-label={`Switch profile: ${selectedProfile === "diabetes" ? "Metabolic Diseases & Diabetes" : "Cardiovascular"}`} aria-expanded={profileMenuOpen} aria-controls={profileMenuOpen ? "profile-options" : undefined} onClick={() => setProfileMenuOpen((open) => !open)} className="flex min-h-10 w-full cursor-pointer items-center gap-2 rounded-md border border-zinc-300 bg-white px-2 py-1.5 text-left text-xs font-medium text-zinc-900 hover:border-blue-300 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-500 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-100">
                <span className="min-w-0 flex-1 leading-4">{selectedProfile === "diabetes" ? "Metabolic Diseases & Diabetes" : "Cardiovascular"}</span>
                <SelectedProfileIcon aria-hidden="true" size={17} strokeWidth={1.8} className="shrink-0 text-blue-700 dark:text-blue-300" />
                <svg aria-hidden="true" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" className={`shrink-0 transition-transform ${profileMenuOpen ? "rotate-180" : ""}`}><path d="m6 9 6 6 6-6" /></svg>
              </button>
              {profileMenuOpen && <div id="profile-options" className="absolute inset-x-0 top-full z-50 mt-1 overflow-hidden rounded-md border border-zinc-200 bg-white p-1 shadow-lg dark:border-zinc-700 dark:bg-zinc-900">
                {(["cardiovascular", "diabetes"] as const).map((option) => {
                  const OptionIcon = activeProfileIcons[option];
                  return <button key={option} type="button" aria-current={option === selectedProfile ? "true" : undefined} onClick={() => switchProfile(option)} className="flex w-full cursor-pointer items-center gap-2 rounded px-2 py-2 text-left text-xs leading-4 text-zinc-900 hover:bg-blue-50 focus-visible:bg-blue-50 focus-visible:outline-none dark:text-zinc-100 dark:hover:bg-zinc-800 dark:focus-visible:bg-zinc-800"><span className="min-w-0 flex-1">{option === "diabetes" ? "Metabolic Diseases & Diabetes" : "Cardiovascular"}</span><OptionIcon aria-hidden="true" size={17} strokeWidth={1.8} className="shrink-0 text-blue-700 dark:text-blue-300" /></button>;
                })}
              </div>}
            </div>
          </div>
        </div>

        <nav aria-label="Main navigation" className="dashboard-nav min-h-0 flex-1 space-y-1 overflow-y-auto px-3">
          {navigation.map((item) => (
            <div key={item.label}>
              {item.label === "AI Search" && (
                <div className="mb-1 mt-2 px-3 text-[10px] font-semibold uppercase tracking-[0.16em] text-zinc-500 dark:text-zinc-400">Review</div>
              )}
              {item.label === "Companies" && (
                <div className="mb-1 mt-3 px-3 text-[10px] font-semibold uppercase tracking-[0.16em] text-zinc-500 dark:text-zinc-400">Explore</div>
              )}
              {item.label === "Sources" && (
                <div className="mb-1 mt-3 px-3 text-[10px] font-semibold uppercase tracking-[0.16em] text-zinc-500 dark:text-zinc-400">
                  Operations
                </div>
              )}
              {item.href === "/" ? (
                <>
                  <button
                    type="button"
                    aria-current={sectionPath === "/" ? "page" : undefined}
                    aria-expanded={dashboardExpanded}
                    aria-controls="dashboard-sections"
                    onClick={() => setDashboardExpanded((expanded) => !expanded)}
                    className="sidebar-nav-item flex w-full cursor-pointer items-center gap-3 rounded-md px-3 py-2.5 text-left text-sm font-medium"
                  >
                    <Icon name={item.icon} />
                    <span className="flex-1">{item.label}</span>
                    <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" className={dashboardExpanded ? "rotate-180 transition-transform" : "transition-transform"}>
                      <path d="m6 9 6 6 6-6" />
                    </svg>
                  </button>
                  <div id="dashboard-sections" className="dashboard-submenu" data-expanded={dashboardExpanded} inert={!dashboardExpanded}>
                    <div className="min-h-0 overflow-hidden">
                    <div className="ml-6 border-l border-zinc-200 py-1 dark:border-zinc-800">
                      {dashboardSections.map((section) => (
                        <a
                          key={section.id}
                          href={`${profile ? profilePath(profile, "/") : "/cardiovascular"}#${section.id}`}
                          onClick={onNavigate}
                          className="block rounded-r-md px-3 py-1.5 text-xs leading-5 text-zinc-600 hover:bg-zinc-100 hover:text-zinc-950 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 dark:text-zinc-300 dark:hover:bg-zinc-900 dark:hover:text-white"
                        >
                          {section.label}
                        </a>
                      ))}
                    </div>
                    </div>
                  </div>
                </>
              ) : item.href ? (
                <Link
                  href={item.href}
                  aria-current={sectionPath === item.href ? "page" : undefined}
                  className="sidebar-nav-item flex items-center gap-3 rounded-md px-3 py-2.5 text-sm font-medium"
                  onClick={onNavigate}
                >
                  <Icon name={item.icon} />
                  <span>{item.label}</span>
                  {((item.href === "/leads" && leadCount !== null) || (item.href === "/approved-leads" && approvedCount !== null)) && (
                    <span className="nav-count" data-count-size={(item.href === "/leads" ? leadCount : approvedCount)! >= 1000 ? "large" : (item.href === "/leads" ? leadCount : approvedCount)! >= 100 ? "medium" : "small"} aria-label={`${item.href === "/leads" ? leadCount : approvedCount} ${item.label}`}>
                      {(item.href === "/leads" ? leadCount : approvedCount)!.toLocaleString()}
                    </span>
                  )}
                </Link>
              ) : (
                <div
                  aria-disabled="true"
                  title="This view will be connected as the local data pipeline is implemented."
                  className="flex cursor-not-allowed items-center gap-3 rounded-md px-3 py-2.5 text-sm text-zinc-500 dark:text-zinc-400"
                >
                  <Icon name={item.icon} />
                  <span>{item.label}</span>
                </div>
              )}
            </div>
          ))}
        </nav>

      </aside>
      <div className="app-content flex min-h-screen flex-col lg:ml-64">
        {profile && backgroundPhoto?.profile === profile && <>
          <div className="profile-background" style={{ backgroundImage: `url("${backgroundPhoto.photo.imageUrl}")` } as CSSProperties} aria-hidden="true" />
          <div className="profile-credit">Photo by <a href={backgroundPhoto.photo.photographerUrl} target="_blank" rel="noopener noreferrer">{backgroundPhoto.photo.photographer}</a> on <a href={backgroundPhoto.photo.photoUrl} target="_blank" rel="noopener noreferrer">Unsplash</a></div>
        </>}
        <div className="flex items-center justify-between px-4 pt-5 sm:px-6 lg:hidden">
          <div>
            <div className="text-sm font-semibold tracking-[0.12em]">CRO</div>
            <div className="mt-0.5 text-[10px] tracking-[0.14em] text-zinc-500">SPONSOR INTELLIGENCE</div>
          </div>
          <button ref={mobileMenuButtonRef} type="button" onClick={() => setMobileOpen(true)} className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-md border border-zinc-200 p-2 text-zinc-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 dark:border-zinc-800 dark:text-zinc-200" aria-label="Open navigation" aria-expanded={mobileOpen}>
            <Icon name="dashboard" />
          </button>
        </div>
        <div className="flex-1">{children}</div>
        <footer className="site-footer relative mt-16 border-t border-zinc-200/80 bg-white/90 px-6 py-12 backdrop-blur-sm dark:border-zinc-800 dark:bg-zinc-950/90 sm:px-10 lg:px-12" aria-label="Site footer">
          <div className="mx-auto grid max-w-7xl gap-10 md:grid-cols-[minmax(0,2fr)_repeat(3,minmax(0,1fr))]">
            <div className="max-w-sm">
              <p className="text-xs font-bold uppercase tracking-[0.18em] text-[var(--accent)]">CRO Sponsor Intelligence</p>
              <p className="mt-4 text-sm leading-7 text-zinc-600 dark:text-zinc-300">Discover clinical research signals across public sources. Explore studies, funding, company announcements, and tenders through configurable therapeutic profiles.</p>
            </div>
            <div><h2 className="text-xs font-bold uppercase tracking-[0.16em] text-zinc-950 dark:text-white">Explore</h2><ul className="mt-4 space-y-3 text-sm text-zinc-600 dark:text-zinc-300">{[{ label: "Dashboard", href: "/" }, { label: "Leads", href: "/leads" }, { label: "Companies", href: "/companies" }, { label: "Company Atlas", href: "/company-atlas" }, { label: "Clinical Trials", href: "/clinical-trials" }, { label: "Sources", href: "/sources" }, { label: "Search History", href: "/search-history" }].map((link) => <li key={link.href}><Link className="footer-link" href={link.href}>{link.label}</Link></li>)}</ul></div>
            <div><h2 className="text-xs font-bold uppercase tracking-[0.16em] text-zinc-950 dark:text-white">Pilot profiles</h2><ul className="mt-4 space-y-3 text-sm text-zinc-600 dark:text-zinc-300"><li>Cardiovascular Medicine</li><li>Metabolic Diseases &amp; Diabetes</li></ul></div>
            <div><h2 className="text-xs font-bold uppercase tracking-[0.16em] text-zinc-950 dark:text-white">About</h2><ul className="mt-4 space-y-3 text-sm text-zinc-600 dark:text-zinc-300"><li><Link className="footer-link" href="/about#how-it-works">How it works</Link></li><li><Link className="footer-link" href="/sources">Data sources</Link></li><li><Link className="footer-link" href="/about#methodology">Methodology</Link></li><li><a className="footer-link" href="https://github.com/markovukicevic/cro-sponsor-intelligence-platform-public" target="_blank" rel="noopener noreferrer">GitHub <span aria-hidden="true">↗</span></a></li></ul></div>
          </div>
          <div className="mx-auto mt-12 max-w-7xl border-t border-zinc-200 pt-6 text-xs text-zinc-500 dark:border-zinc-800 dark:text-zinc-400">© {currentYear === null ? "" : `${currentYear} `}CRO Sponsor Intelligence Platform</div>
        </footer>
      </div>
    </div></PeriodContext.Provider>
  );
}
