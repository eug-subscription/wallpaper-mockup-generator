"use server";
// Library actions, run on the server with the internal API token.
import { refresh } from "next/cache";
import { api, ApiError } from "@/lib/api";
import type { ActionResult, FixInput, SyncAnswer, SyncResult } from "@/lib/types";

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

// The estimated size, judged on the renders: the room becomes Ready, to approve next.
export async function sizeLooksRight(id: number) {
  return run(`/mockups/${id}/size-ok`);
}

// The blank wall compared with the photo: the AI changed nothing that matters.
export async function roomLooksRight(id: number) {
  return run(`/mockups/${id}/room-ok`);
}

export async function exclude(id: number, reason: string) {
  return run(`/mockups/${id}/exclude`, { reason });
}

export async function prepare(id: number) {
  return run(`/mockups/${id}/prepare`);
}

// Has the AI clean the room photo again: paid, where Prepare again replays the mockup's saved AI answers.
export async function newPlate(id: number) {
  return run(`/mockups/${id}/prepare`, { new_plate: true });
}

export async function prepareMany(ids: number[]) {
  return run("/mockups/prepare", { ids });
}

// Checks Drive now; the API waits briefly for the job, so the library can say what changed.
export async function syncDrive(): Promise<SyncResult> {
  try {
    const answer = await api<SyncAnswer>("/mockups/sync", { method: "POST" });
    refresh();
    return { ok: true, ...answer };
  } catch (e) {
    return { ok: false, error: e instanceof ApiError ? e.message : "The API isn't reachable." };
  }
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
