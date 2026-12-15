const upstreams: Record<string, string | undefined> = {
  cardiovascular: process.env.API_INTERNAL_URL ?? "http://localhost:8000",
  diabetes: process.env.DIABETES_API_INTERNAL_URL,
};

type Context = { params: Promise<{ profile: string; path: string[] }> };

async function proxy(request: Request, context: Context) {
  const { profile, path } = await context.params;
  const upstream = Object.hasOwn(upstreams, profile) ? upstreams[profile] : undefined;
  if (!upstream || !path.length) return Response.json({ error: "Unknown profile" }, { status: 404 });

  try {
    const identity = await fetch(`${upstream}/api/profile`, { cache: "no-store" });
    if (!identity.ok || (await identity.json()).id !== profile) {
      return Response.json({ error: "Profile API unavailable" }, { status: 502 });
    }

    const incoming = new URL(request.url);
    const target = new URL(`${upstream}/api/${path.map(encodeURIComponent).join("/")}`);
    target.search = incoming.search;
    const headers = new Headers();
    for (const name of ["accept", "content-type"]) {
      const value = request.headers.get(name);
      if (value) headers.set(name, value);
    }
    const response = await fetch(target, {
      method: request.method,
      headers,
      body: request.method === "GET" || request.method === "HEAD" ? undefined : await request.arrayBuffer(),
      cache: "no-store",
    });
    const responseHeaders = new Headers();
    const contentType = response.headers.get("content-type");
    if (contentType) responseHeaders.set("content-type", contentType);
    responseHeaders.set("cache-control", "no-store");
    return new Response(response.body, { status: response.status, headers: responseHeaders });
  } catch {
    return Response.json({ error: "Profile API unavailable" }, { status: 502 });
  }
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
