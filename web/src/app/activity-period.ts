export type Period = "today" | "yesterday" | "7" | "30" | "all";
export type Activity = { first_observed_at: string | null; last_changed_at: string | null };

export function periodBounds(period: Period): { start: Date; end: Date } | null {
  if (period === "all") return null;
  const now = new Date();
  const start = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const end = new Date(start); end.setDate(end.getDate() + 1);
  if (period === "yesterday") { start.setDate(start.getDate() - 1); end.setDate(end.getDate() - 1); }
  if (period === "7" || period === "30") start.setDate(start.getDate() - Number(period) + 1);
  return { start, end };
}

export function activity(item: Activity, period: Period): string | null {
  const bounds = periodBounds(period);
  if (!bounds) return item.last_changed_at ? "Updated" : item.first_observed_at ? "New" : "Date unknown";
  const { start, end } = bounds;
  const inside = (value: string | null) => value !== null && new Date(value) >= start && new Date(value) < end;
  return inside(item.first_observed_at) ? "New" : inside(item.last_changed_at) ? "Updated" : null;
}
