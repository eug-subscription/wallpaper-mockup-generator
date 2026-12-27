// Settings › Review designs: a design added (POST ?w=&kind=&filename=, the file as the body), sent on as uploaded. ?w= is
// the workspace the page was opened in: refused (`stale`) once another is open.
import { NextResponse } from "next/server";
import { apiRaw, detailOf, refusalOf } from "@/lib/api";

export async function POST(request: Request) {
  const params = new URL(request.url).searchParams;
  const kind = params.get("kind") === "mural" ? "mural" : "pattern";
  const res = await apiRaw(`/review-designs/${kind}?filename=${encodeURIComponent(params.get("filename") ?? "")}`, {
    method: "POST",
    tab: params.get("w") ?? "",
    body: await request.arrayBuffer(),
    headers: { "Content-Type": "application/octet-stream" },
  }).catch(() => null);
  if (res?.ok) return NextResponse.json({ ok: true });
  if (!res) return NextResponse.json({ error: "The API isn't reachable." }, { status: 503 });
  const stale = refusalOf(res) === "other-open";
  return NextResponse.json({ error: await detailOf(res), stale }, { status: res.status });
}
