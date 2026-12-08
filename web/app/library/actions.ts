"use server";
// Library actions, run on the server with the internal API token.
import { refresh } from "next/cache";
import { api, ApiError } from "@/lib/api";
import type { ActionResult, FixInput } from "@/lib/types";

async function run(path: string, body?: unknown): Promise<ActionResult> {
  try {
    await api(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });
  } catch (e) {
    return { ok: false, error: e instanceof ApiError ? e.message : "The API isn't reachable." };
  }
  refresh();
  return { ok: true };
}

export async function approve(id: number) {
  return run(`/mockups/${id}/approve`);
}

export async function exclude(id: number, reason: string) {
  return run(`/mockups/${id}/exclude`, { reason });
}

export async function prepare(id: number) {
  return run(`/mockups/${id}/prepare`);
}

export async function prepareNext(limit: number) {
  return run("/mockups/prepare", { limit });
}

export async function syncDrive() {
  return run("/mockups/sync");
}

export async function saveFix(id: number, fix: FixInput) {
  return run(`/mockups/${id}/fix`, fix);
}

export async function setAutoPrepare(on: boolean): Promise<ActionResult> {
  try {
    await api("/settings", { method: "PUT", body: JSON.stringify({ auto_prepare: on }) });
  } catch (e) {
    return { ok: false, error: e instanceof ApiError ? e.message : "The API isn't reachable." };
  }
  refresh();
  return { ok: true };
}
