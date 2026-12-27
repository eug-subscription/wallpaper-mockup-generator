// The bell in the top bar (app/alerts-bell.tsx) reads the errors through here: GET ?limit= lists them (0: the unread
// count alone), POST { ids } marks those read (the ones the panel showed). ?w= is the workspace its page was opened in:
// 409 once another is open; `to` is where someone whose access has ended goes.
import { connection, NextResponse, type NextRequest } from "next/server";
import { apiRaw, failedOf } from "@/lib/api";

async function answer(asked: Promise<Response>) {
  const res = await asked.catch(() => null);
  if (!res) return NextResponse.json({}, { status: 503 });
  if (!res.ok) return NextResponse.json(await failedOf(res), { status: res.status });
  return NextResponse.json(await res.json());
}

export async function GET(request: NextRequest) {
  await connection();
  const params = request.nextUrl.searchParams;
  const limit = Math.min(Math.max(Number(params.get("limit") ?? 50) || 0, 0), 200);
  return answer(apiRaw(`/alerts?limit=${limit}`, { tab: params.get("w") ?? "" }));
}

export async function POST(request: NextRequest) {
  const body = (await request.json().catch(() => ({}))) as { ids?: unknown };
  const ids = Array.isArray(body.ids) ? body.ids.filter((i): i is number => Number.isInteger(i)).slice(0, 200) : [];
  return answer(
    apiRaw("/alerts/seen", {
      method: "POST",
      tab: request.nextUrl.searchParams.get("w") ?? "",
      body: JSON.stringify({ ids }),
      headers: { "Content-Type": "application/json" },
    }),
  );
}
