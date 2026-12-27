// Server-side calls to the API with the internal token (HANDOVER §4.3). Never import this from a client component:
// the token must stay on the server.

import { auth, googleSignIn } from "@/auth";

const API_URL = process.env.API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError"; // instrumentation.ts leaves these to the API's own record
  }
}

// Who's asking, which decides the workspace the API answers for (it refuses an address with none), and is recorded on
// approvals, fixes and the audit log: the signed-in account with Google sign-in (auth.ts); behind the password, the
// first ADMIN_EMAILS address.
async function actingUser(): Promise<string> {
  if (googleSignIn()) return (await auth())?.user?.email ?? "";
  return (process.env.ADMIN_EMAILS ?? "").split(",")[0]?.trim() ?? "";
}

async function headers(extra?: HeadersInit): Promise<Headers> {
  const h = new Headers(extra);
  h.set("Authorization", `Bearer ${process.env.INTERNAL_API_TOKEN ?? ""}`);
  const user = await actingUser();
  if (user) h.set("X-User-Email", user);
  return h;
}

export async function apiRaw(path: string, init: RequestInit = {}): Promise<Response> {
  return fetch(`${API_URL}${path}`, { ...init, cache: "no-store", headers: await headers(init.headers) });
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const h = new Headers(init.headers);
  if (init.body) h.set("Content-Type", "application/json");
  const res = await apiRaw(path, { ...init, headers: h });
  if (!res.ok) {
    const body = (await res.json().catch(() => ({}))) as { detail?: unknown };
    const detail = typeof body.detail === "string" ? body.detail : res.statusText;
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}
