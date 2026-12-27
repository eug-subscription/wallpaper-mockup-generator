// What every Server Action does: ask the API to change something, from a page opened in workspace `tab`, and give the
// button a readable answer. Server only (lib/api.ts).
import { refresh } from "next/cache";
import { apiRaw, detailOf, refusalOf, wayOut } from "./api";
import type { Failed } from "./types";

type Ask = { method?: "POST" | "PUT" | "DELETE" | "GET"; body?: unknown; tab: string | null; refreshes?: boolean };

// `tab` is null only on /admin, whose actions name the workspace they change. `refreshes`: the page's data is read
// again once it's done.
export async function act<T = unknown>(
  path: string,
  { method = "POST", body, tab, refreshes = true }: Ask,
): Promise<{ ok: true; data: T } | Failed> {
  let res: Response;
  try {
    res = await apiRaw(path, {
      method,
      tab: tab ?? undefined,
      ...(body === undefined ? {} : { body: JSON.stringify(body), headers: { "Content-Type": "application/json" } }),
    });
  } catch {
    return { ok: false, error: "The API isn't reachable." };
  }
  if (!res.ok) {
    const why = refusalOf(res);
    // `stale` stops the page's own refreshing, and `to` takes someone whose access has ended to the sign-in page: both
    // in the browser (lib/settle.ts)
    return { ok: false, error: await detailOf(res), stale: why === "other-open", to: wayOut(why) ?? undefined };
  }
  const data = (await res.json()) as T;
  if (refreshes) refresh();
  return { ok: true, data };
}
