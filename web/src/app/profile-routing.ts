export type ProfileId = "cardiovascular" | "diabetes";

export function profileFromPath(pathname: string): ProfileId | null {
  const first = pathname.split("/")[1];
  return first === "cardiovascular" || first === "diabetes" ? first : null;
}

export function profilePath(profile: ProfileId, path: string): string {
  return `/${profile}${path === "/" ? "" : path}`;
}

export function profileFetch(input: string, init?: RequestInit): Promise<Response> {
  const profile = profileFromPath(window.location.pathname);
  if (!profile || !input.startsWith("/api/backend/")) {
    return Promise.reject(new Error("Profile URL is required for backend requests"));
  }
  return fetch(`/api/profiles/${profile}/${input.slice("/api/backend/".length)}`, init);
}
