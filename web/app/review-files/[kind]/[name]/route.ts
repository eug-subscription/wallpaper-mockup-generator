// A review design at most 640 px, for Settings, fetched from the API server-side so the browser never sees the token.
import { apiRaw } from "@/lib/api";

export async function GET(request: Request, ctx: RouteContext<"/review-files/[kind]/[name]">) {
  const { kind, name } = await ctx.params;
  if (kind !== "pattern" && kind !== "mural") return new Response("Not found", { status: 404 });
  const w = new URL(request.url).searchParams.get("w") ?? ""; // the workspace's tag, as on every image address
  const res = await apiRaw(`/review-designs/${kind}/${encodeURIComponent(name)}?w=${encodeURIComponent(w)}`);
  if (!res.ok) return new Response("Not found", { status: res.status, headers: { "Cache-Control": "no-store" } });
  return new Response(res.body, {
    headers: { "Content-Type": "image/jpeg", "Cache-Control": "private, max-age=31536000, immutable" },
  });
}
