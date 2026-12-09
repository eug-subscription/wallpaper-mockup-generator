// Server-side calls to the API with the internal token (HANDOVER §4.3). Never import this from a client component:
// the token must stay on the server.

const API_URL = process.env.API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

// Until Google sign-in (later), the first ADMIN_EMAILS address is recorded on approvals, fixes and the audit log.
function actingUser(): string {
  return (process.env.ADMIN_EMAILS ?? "").split(",")[0]?.trim() ?? "";
}

function headers(extra?: HeadersInit): Headers {
  const h = new Headers(extra);
  h.set("Authorization", `Bearer ${process.env.INTERNAL_API_TOKEN ?? ""}`);
  const user = actingUser();
  if (user) h.set("X-User-Email", user);
  return h;
}

export async function apiRaw(path: string, init: RequestInit = {}): Promise<Response> {
  return fetch(`${API_URL}${path}`, { ...init, cache: "no-store", headers: headers(init.headers) });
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
