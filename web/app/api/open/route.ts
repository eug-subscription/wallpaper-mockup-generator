// Whether workspace ?w= is still the one open, for a page about to refresh itself (lib/tab.tsx): 200, or 409 when
// another is, or 403 when the account's access has ended.
import { connection } from "next/server";
import { apiRaw } from "@/lib/api";

export async function GET(request: Request) {
  await connection();
  const res = await apiRaw("/me", { tab: new URL(request.url).searchParams.get("w") ?? "" }).catch(() => null);
  return new Response(null, { status: res?.status ?? 503, headers: { "Cache-Control": "no-store" } });
}
