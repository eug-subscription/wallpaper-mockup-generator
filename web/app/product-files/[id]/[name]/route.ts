// Review-grid previews and full-size views, fetched from the API server-side so the browser never sees the token.
import { apiRaw } from "@/lib/api";

export async function GET(_request: Request, ctx: RouteContext<"/product-files/[id]/[name]">) {
  const { id, name } = await ctx.params;
  if (!/^\d+$/.test(id) || !/^\d+-v\d+(-full)?\.jpg$/.test(name)) return new Response("Not found", { status: 404 });
  const res = await apiRaw(`/products/${id}/files/${name}`);
  if (!res.ok) return new Response("Not found", { status: res.status });
  return new Response(res.body, {
    headers: { "Content-Type": "image/jpeg", "Cache-Control": "private, max-age=31536000, immutable" },
  });
}
