// Server-side calls to the API with the internal token (HANDOVER §4.3). Never import this from a client component:
// the token must stay on the server.
//
// Each says who's asking, and which workspace a platform admin has open (a cookie, set on /admin; a member has only
// their own, whatever it says). Whatever changes something also says which workspace its page was opened in (`tab`),
// and the API refuses it when that's not the one open now (WORKSPACES_PLAN.md).

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { cache } from "react";
import { auth, googleSignIn } from "@/auth";
import { API_URL, tokenHeader } from "./api-base";
import type { Failed, Me } from "./types";

export const OPEN_COOKIE = "workspace"; // the tag of the workspace a platform admin has open

// Why the API refused someone (its X-Refused header, api/workspaces.py)
export type Refusal = "no-access" | "paused" | "none-open" | "other-open";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError"; // instrumentation.ts leaves these to the API's own record
  }
}

// The signed-in account with Google sign-in (auth.ts); behind the password, the first ADMIN_EMAILS address. It decides
// the workspace, and is recorded on approvals, fixes and the history log.
async function actingUser(): Promise<string> {
  if (googleSignIn()) return (await auth())?.user?.email ?? "";
  return (process.env.ADMIN_EMAILS ?? "").split(",")[0]?.trim() ?? "";
}

type Asked = RequestInit & { tab?: string; opened?: string };

export async function apiRaw(path: string, { tab, opened, ...init }: Asked = {}): Promise<Response> {
  const h = new Headers(init.headers);
  for (const [k, v] of Object.entries(tokenHeader())) h.set(k, v);
  h.set("X-User-Email", await actingUser());
  h.set("X-Workspace", opened ?? (await cookies()).get(OPEN_COOKIE)?.value ?? "");
  if (tab) h.set("X-Tab", tab);
  return fetch(`${API_URL}${path}`, { ...init, cache: "no-store", headers: h });
}

export function refusalOf(res: Response): Refusal | null {
  return res.headers.get("x-refused") as Refusal | null;
}

// Where someone refused goes: the sign-in page, which says why; a platform admin with no workspace open, to /admin.
export function wayOut(why: Refusal | null): string | null {
  if (why === "no-access") return "/signin?error=removed";
  if (why === "paused") return "/signin?error=paused";
  return why === "none-open" ? "/admin" : null;
}

export async function detailOf(res: Response): Promise<string> {
  const body = (await res.json().catch(() => ({}))) as { detail?: unknown };
  return typeof body.detail === "string" ? body.detail : res.statusText || `The API answered ${res.status}.`;
}

// What went wrong, for the browser: `stale` stops the page's own refreshing, and `to` takes someone whose access has
// ended to the sign-in page (lib/settle.ts).
export async function failedOf(res: Response): Promise<Failed> {
  const why = refusalOf(res);
  return { ok: false, error: await detailOf(res), stale: why === "other-open", to: wayOut(why) ?? undefined };
}

// For pages: the answer, or the way out for someone refused.
export async function api<T>(path: string): Promise<T> {
  const res = await apiRaw(path);
  if (res.ok) return (await res.json()) as T;
  const out = wayOut(refusalOf(res));
  if (out) redirect(out);
  throw new ApiError(res.status, await detailOf(res));
}

// Who's signed in and where, asked once per request: for the top bar, and for each page (lib/in-workspace.tsx). Null
// when it can't be told, or they're refused: the page itself then says so.
export const whoami = cache(async (): Promise<Me | null> => {
  const res = await apiRaw("/me").catch(() => null);
  return res?.ok ? ((await res.json()) as Me) : null;
});
