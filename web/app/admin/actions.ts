"use server";
// The platform admin's actions (api/admin.py): each names the workspace it changes, so none depends on the one open.
// For anyone else the API answers "not found".
import { cookies } from "next/headers";
import { act } from "@/lib/act";
import { apiRaw, detailOf, OPEN_COOKIE, refusalOf, wayOut } from "@/lib/api";
import type { ActionResult, GuidePlatform, Me } from "@/lib/types";

const one = (tag: string) => `/admin/workspaces/${encodeURIComponent(tag)}`;

export async function createWorkspace(name: string): Promise<ActionResult> {
  return act("/admin/workspaces", { tab: null, body: { name } });
}

export async function renameWorkspace(tag: string, name: string): Promise<ActionResult> {
  return act(one(tag), { method: "PUT", tab: null, body: { name } });
}

export async function addMember(tag: string, email: string): Promise<ActionResult> {
  return act(`${one(tag)}/members`, { tab: null, body: { email } });
}

export async function removeMember(tag: string, email: string): Promise<ActionResult> {
  return act(`${one(tag)}/members/${encodeURIComponent(email)}`, { method: "DELETE", tab: null });
}

// What it may spend on AI in a month, in dollars; null: no limit.
export async function setCap(tag: string, usd: number | null): Promise<ActionResult> {
  return act(`${one(tag)}/cap`, { method: "PUT", tab: null, body: { usd } });
}

export async function setPaused(tag: string, paused: boolean): Promise<ActionResult> {
  return act(`${one(tag)}/pause`, { method: "PUT", tab: null, body: { paused } });
}

export async function removeGuide(tag: string, platform: GuidePlatform): Promise<ActionResult> {
  return act(`${one(tag)}/guides/${platform}`, { method: "DELETE", tab: null });
}

// Delete the cached photos that rooms have too, in the background.
export async function clearCache(): Promise<ActionResult> {
  return act("/admin/cache/clear", { tab: null });
}

// The server's own errors that /admin › Errors has shown.
export async function markErrorsSeen(ids: number[]): Promise<ActionResult> {
  return act("/admin/errors/seen", { tab: null, body: { ids } });
}

// Open a workspace in this browser: kept in a cookie, which the API heeds from a platform admin alone. The browser
// then loads the app afresh, as nothing of the workspace before may stay.
export async function openWorkspace(tag: string): Promise<ActionResult> {
  const res = await apiRaw("/me", { opened: tag }).catch(() => null);
  if (!res) return { ok: false, error: "The API isn't reachable." };
  if (!res.ok) return { ok: false, error: await detailOf(res), to: wayOut(refusalOf(res)) ?? undefined };
  const me = (await res.json()) as Me;
  if (!me.admin || me.workspace?.tag !== tag) return { ok: false, error: "That workspace isn't there any more." };
  (await cookies()).set(OPEN_COOKIE, tag, {
    httpOnly: true,
    sameSite: "lax",
    secure: (process.env.AUTH_URL ?? "").startsWith("https://"),
    maxAge: 30 * 24 * 3600, // as long as a sign-in lasts
    path: "/",
  });
  return { ok: true };
}
