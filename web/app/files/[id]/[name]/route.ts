// Preview images, fetched from the API server-side so the browser never sees the internal token.
import { apiRaw } from "@/lib/api";

export async function GET(request: Request, ctx: RouteContext<"/files/[id]/[name]">) {
  const { id, name } = await ctx.params;
  if (!/^\d+$/.test(id) || !/^[a-z_]+\.(jpg|png)$/.test(name)) return new Response("Not found", { status: 404 });
  const w = new URL(request.url).searchParams.get("w") ?? ""; // the workspace's tag (lib/types.ts fileUrl)
  const res = await apiRaw(`/mockups/${id}/files/${name}?w=${encodeURIComponent(w)}`);
  // not kept: an address of another workspace, in a tab left open, is "not found" only while this one is open
  if (!res.ok) return new Response("Not found", { status: res.status, headers: { "Cache-Control": "no-store" } });
  return new Response(res.body, {
    headers: {
      "Content-Type": res.headers.get("content-type") ?? "application/octet-stream",
      "Cache-Control": "private, max-age=31536000, immutable",
    },
  });
}
