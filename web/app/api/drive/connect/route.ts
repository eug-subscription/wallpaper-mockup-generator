// Connect Drive (HANDOVER §9): send the admin to Google's consent screen for the drive.file scope, with offline
// access so the API gets a refresh token. A random state in a short-lived cookie guards the callback.
import { randomBytes } from "node:crypto";
import { cookies } from "next/headers";
import { connection, NextResponse } from "next/server";
import { api } from "@/lib/api";
import type { DriveStatus } from "@/lib/types";

export async function GET() {
  await connection(); // read the env at request time: a build has no Google values, and would fix the redirect
  const base = process.env.AUTH_URL ?? "";
  const clientId = process.env.AUTH_GOOGLE_ID ?? "";
  if (!base || !clientId) {
    return NextResponse.redirect(new URL("/settings?drive_error=not_configured", base || "http://localhost:3000"));
  }
  const { scopes } = await api<DriveStatus>("/drive");
  const state = randomBytes(16).toString("hex");
  (await cookies()).set("drive_oauth_state", state, {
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
