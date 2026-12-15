export async function profilePhotoResponse(query: string, requiredDescription?: RegExp) {
  const key = process.env.UNSPLASH_ACCESS_KEY;
  if (!key) return Response.json({ error: "Unsplash is not configured" }, { status: 503 });

  try {
    const url = new URL("https://api.unsplash.com/photos/random");
    url.searchParams.set("query", query);
    url.searchParams.set("orientation", "landscape");
    url.searchParams.set("content_filter", "high");
    const response = await fetch(url, {
      headers: { Authorization: `Client-ID ${key}`, "Accept-Version": "v1" }, cache: "no-store", signal: AbortSignal.timeout(8000) },
    );
    if (!response.ok) throw new Error(`Unsplash returned ${response.status}`);

    const photo = await response.json() as {
      urls?: { regular?: string };
      links?: { html?: string };
      user?: { name?: string; links?: { html?: string } };
      alt_description?: string | null;
      description?: string | null;
    };
    if (requiredDescription && !requiredDescription.test(`${photo.alt_description ?? ""} ${photo.description ?? ""}`)) {
      throw new Error("Unsplash returned an unrelated photo");
    }
    const imageUrl = photo.urls?.regular;
    const photoUrl = photo.links?.html;
    const photographer = photo.user?.name;
    const photographerUrl = photo.user?.links?.html;
    if (!imageUrl || new URL(imageUrl).hostname !== "images.unsplash.com" || !photoUrl || !photographer || !photographerUrl) {
      throw new Error("Unsplash returned incomplete photo data");
    }
    return Response.json({ imageUrl, photoUrl, photographer, photographerUrl }, { headers: { "Cache-Control": "no-store" } });
  } catch {
    return Response.json({ error: "Could not load a profile photo" }, { status: 502 });
  }
}
