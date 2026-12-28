// /admin › Workspaces: the template of a workspace's "How to measure your wall" image (POST ?tag=&platform=, the file as
// the body), sent on as uploaded; the API checks it, and that it's the platform admin who sends it. It names the
// workspace it changes, so it doesn't matter which one is open.
import { NextResponse } from "next/server";
import { apiRaw, failedOf } from "@/lib/api";

export async function POST(request: Request) {
  const params = new URL(request.url).searchParams;
  const platform = params.get("platform") === "shopify" ? "shopify" : "etsy";
  const res = await apiRaw(`/admin/workspaces/${encodeURIComponent(params.get("tag") ?? "")}/guides/${platform}`, {
    method: "PUT",
    body: await request.arrayBuffer(),
    headers: { "Content-Type": "application/octet-stream" },
  }).catch(() => null);
  if (res?.ok) return NextResponse.json({ ok: true });
  if (!res) return NextResponse.json({ error: "The API isn't reachable." }, { status: 503 });
  return NextResponse.json(await failedOf(res), { status: res.status });
}
