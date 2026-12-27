// Where the API is, and the header that says it's the web app's server asking. Server only: the token never reaches the
// browser. Apart from lib/api.ts, for auth.ts, which that imports.
export const API_URL = process.env.API_URL ?? "http://localhost:8000";

export function tokenHeader(): Record<string, string> {
  return { Authorization: `Bearer ${process.env.INTERNAL_API_TOKEN ?? ""}` };
}
