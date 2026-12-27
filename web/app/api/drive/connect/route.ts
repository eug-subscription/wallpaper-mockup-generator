// Connect Drive (HANDOVER §9): off to Google's consent screen for the drive.file scope, with offline access so the API
// gets a refresh token. A random state in a short-lived cookie guards the callback, and beside it goes the workspace the
// page was opened in (?w=), so that opening another half-way can't attach Drive to the wrong one.
import { randomBytes } from "node:crypto";
import { cookies } from "next/headers";
import { connection, NextResponse } from "next/server";
import { apiRaw, refusalOf, wayOut } from "@/lib/api";
import type { DriveStatus } from "@/lib/types";

export async function GET(request: Request) {
  await connection(); // read the env at request time: a build has no Google values, and would fix the redirect
  const base = process.env.AUTH_URL ?? "";
  const clientId = process.env.AUTH_GOOGLE_ID ?? "";
  if (!base || !clientId) {
    return NextResponse.redirect(new URL("/settings?drive_error=not_configured", base || "http://localhost:3000"));
  }
  const tab = new URL(request.url).searchParams.get("w") ?? "";
  const res = await apiRaw("/drive", { tab });
  if (!tab || !res.ok) {
    const why = refusalOf(res);
    const to = wayOut(why) ?? `/settings?drive_error=${why === "other-open" || !tab ? "other_workspace" : "api"}`;
    return NextResponse.redirect(new URL(to, base));
  }
  const { scopes } = (await res.json()) as DriveStatus;
  const state = randomBytes(16).toString("hex");
  (await cookies()).set("drive_oauth_state", `${state}.${tab}`, {
    httpOnly: true,
    sameSite: "lax",
    secure: base.startsWith("https://"),
    maxAge: 600,
    path: "/api/drive",
  });
  const url = new URL("https://accounts.google.com/o/oauth2/v2/auth");
  url.search = new URLSearchParams({
    client_id: clientId,
    redirect_uri: `${base}/api/drive/callback`,
    response_type: "code",
    scope: scopes,
    access_type: "offline",
    prompt: "consent",
    state,
  }).toString();
  return NextResponse.redirect(url);
}
