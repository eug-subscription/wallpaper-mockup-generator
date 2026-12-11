// The bell in the top bar (app/alerts-bell.tsx) reads the errors through here: GET ?limit= lists them (0: the unread
// count alone), POST { ids } marks those read (the ones the panel showed).
import { connection, NextResponse, type NextRequest } from "next/server";
import { api } from "@/lib/api";
import type { AlertList } from "@/lib/types";

export async function GET(request: NextRequest) {
  await connection();
  const limit = Math.min(Math.max(Number(request.nextUrl.searchParams.get("limit") ?? 50) || 0, 0), 200);
  return NextResponse.json(await api<AlertList>(`/alerts?limit=${limit}`));
}

export async function POST(request: NextRequest) {
  const body = (await request.json().catch(() => ({}))) as { ids?: unknown };
  const ids = Array.isArray(body.ids) ? body.ids.filter((i): i is number => Number.isInteger(i)).slice(0, 200) : [];
  return NextResponse.json(
    await api<{ seen: number }>("/alerts/seen", { method: "POST", body: JSON.stringify({ ids }) }),
  );
}
