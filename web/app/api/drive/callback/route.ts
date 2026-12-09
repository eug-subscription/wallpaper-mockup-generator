// Google's redirect after Connect Drive: check the state, hand the code to the API (which swaps it for a refresh
// token and stores it encrypted), then back to Settings to pick the output folder.
import { cookies } from "next/headers";
import { NextResponse, type NextRequest } from "next/server";
import { api, ApiError } from "@/lib/api";

export async function GET(request: NextRequest) {
  const base = process.env.AUTH_URL ?? "";
  const back = (query: string) => NextResponse.redirect(new URL(`/settings?${query}`, base));
  const params = request.nextUrl.searchParams;
  const jar = await cookies();
  const expected = jar.get("drive_oauth_state")?.value;
  jar.delete({ name: "drive_oauth_state", path: "/api/drive" });
  if (params.get("error")) return back(`drive_error=${encodeURIComponent(params.get("error") ?? "")}`);
  const code = params.get("code");
  if (!code || !expected || params.get("state") !== expected) return back("drive_error=state");
  try {
    await api("/drive/oauth", {
      method: "POST",
      body: JSON.stringify({ code, redirect_uri: `${base}/api/drive/callback` }),
    });
  } catch (e) {
    return back(`drive_error=${encodeURIComponent(e instanceof ApiError ? e.message : "api")}`);
  }
  return back("pick=1");
}
