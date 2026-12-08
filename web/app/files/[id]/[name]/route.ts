// Preview images, fetched from the API server-side so the browser never sees the internal token.
import { apiRaw } from "@/lib/api";

export async function GET(_request: Request, ctx: RouteContext<"/files/[id]/[name]">) {
  const { id, name } = await ctx.params;
  if (!/^\d+$/.test(id) || !/^[a-z_]+\.(jpg|png)$/.test(name)) return new Response("Not found", { status: 404 });
  const res = await apiRaw(`/mockups/${id}/files/${name}`);
  if (!res.ok) return new Response("Not found", { status: res.status });
  return new Response(res.body, {
    headers: {
      "Content-Type": res.headers.get("content-type") ?? "application/octet-stream",
      "Cache-Control": "private, max-age=31536000, immutable",
    },
  });
}
