// Google's redirect after Connect Drive: check the state, hand the code to the API (which swaps it for a refresh
// token and stores it encrypted), then back to Settings to pick the output folder. The API connects it to the workspace
// that asked (app/api/drive/connect), and refuses once another is open.
import { cookies } from "next/headers";
import { NextResponse, type NextRequest } from "next/server";
import { apiRaw, detailOf, refusalOf, wayOut } from "@/lib/api";

export async function GET(request: NextRequest) {
  const base = process.env.AUTH_URL ?? "";
  const back = (query: string) => NextResponse.redirect(new URL(`/settings?${query}`, base));
  const params = request.nextUrl.searchParams;
  const jar = await cookies();
  const [expected, tab] = (jar.get("drive_oauth_state")?.value ?? "").split(".");
  jar.delete({ name: "drive_oauth_state", path: "/api/drive" });
  if (params.get("error")) return back(`drive_error=${encodeURIComponent(params.get("error") ?? "")}`);
  const code = params.get("code");
  if (!code || !expected || !tab || params.get("state") !== expected) return back("drive_error=state");
  const res = await apiRaw("/drive/oauth", {
    method: "POST",
    tab,
    body: JSON.stringify({ code, redirect_uri: `${base}/api/drive/callback` }),
    headers: { "Content-Type": "application/json" },
  }).catch(() => null);
  if (res?.ok) return back("pick=1");
  const why = res && refusalOf(res);
  const out = wayOut(why);
  if (out) return NextResponse.redirect(new URL(out, base));
  const error = why === "other-open" ? "other_workspace" : res ? await detailOf(res) : "api";
  return back(`drive_error=${encodeURIComponent(error)}`);
}
