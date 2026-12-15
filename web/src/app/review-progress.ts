"use client";

import { useEffect, useState } from "react";

export type Changeset = Record<string, { title: string; details: Record<string, string> }>;
export type ReviewStatus = "reviewed" | "saved" | "dismissed" | "approved";
type Decision = { status: ReviewStatus; changeset: Changeset };
const PREFIX = "cro-lead-review-v1:";

export function changes(previous: Changeset, current: Changeset): string[] {
  const notes: string[] = [];
  for (const [url, item] of Object.entries(current)) {
    const old = previous[url];
    if (!old) {
      notes.push(`Evidence added: ${item.title}`);
      continue;
    }
    for (const [label, value] of Object.entries(item.details)) {
      if (value !== old.details[label]) {
        notes.push(`${label}: ${old.details[label] || "Unknown"} → ${value || "Unknown"}`);
      }
    }
  }
  for (const [url, item] of Object.entries(previous)) {
    if (!current[url]) notes.push(`Evidence no longer available: ${item.title}`);
  }
  return notes;
}

export function useReviewProgress(profile: string | undefined) {
  const [decisions, setDecisions] = useState<Record<string, Decision> | null>(null);
  const [storageError, setStorageError] = useState(false);
  useEffect(() => {
    if (!profile) return;
    const key = PREFIX + profile;
    function load() {
      try {
        setDecisions(JSON.parse(localStorage.getItem(key) ?? "{}"));
        setStorageError(false);
      } catch {
        setDecisions({});
        setStorageError(true);
      }
    }
    load();
    window.addEventListener("storage", load);
    window.addEventListener("cro-review-changed", load);
    return () => { window.removeEventListener("storage", load); window.removeEventListener("cro-review-changed", load); };
  }, [profile]);

  function save(id: string, status: ReviewStatus, changeset: Changeset) {
    if (!profile) return;
    const key = PREFIX + profile;
    try {
      const current = JSON.parse(localStorage.getItem(key) ?? "{}") as Record<string, Decision>;
      const next = { ...current, [id]: { status, changeset } };
      localStorage.setItem(key, JSON.stringify(next));
      setDecisions(next);
      window.dispatchEvent(new Event("cro-review-changed"));
      setStorageError(false);
    } catch {
      setStorageError(true);
    }
  }
  return { decisions, save, storageError };
}
