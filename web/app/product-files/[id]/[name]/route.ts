// Review-grid previews and full-size views, candidate rooms' previews in Swap, the design at most 1024 px
// (design.jpg) and at most 640 px for the Products page (thumb.jpg), and the measuring guides, fetched from the API
// server-side so the browser never sees the token.
import { apiRaw } from "@/lib/api";

export async function GET(request: Request, ctx: RouteContext<"/product-files/[id]/[name]">) {
  const { id, name } = await ctx.params;
  const fixed: Record<string, string> = {
    "design.jpg": "design",
    "thumb.jpg": "thumb",
    "guide-etsy.jpg": "guide/etsy",
    "guide-shopify.jpg": "guide/shopify",
  };
  if (!/^\d+$/.test(id) || !(fixed[name] || /^(\d+-v\d+(-full)?|try-\d+-\d+-[a-z0-9.]+)\.jpg$/.test(name)))
    return new Response("Not found", { status: 404 });
  const w = new URL(request.url).searchParams.get("w") ?? ""; // the workspace's tag (lib/types.ts previewUrl)
  const res = await apiRaw(`/products/${id}/${fixed[name] ?? `files/${name}`}?w=${encodeURIComponent(w)}`);
  // not kept: an address of another workspace, in a tab left open, is "not found" only while this one is open
  if (!res.ok) return new Response("Not found", { status: res.status, headers: { "Cache-Control": "no-store" } });
  return new Response(res.body, {
    headers: { "Content-Type": "image/jpeg", "Cache-Control": "private, max-age=31536000, immutable" },
  });
}
