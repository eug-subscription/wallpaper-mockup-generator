"use server";
// Library actions, run on the server with the internal API token. `tab`: the workspace the page was opened in (lib/tab.tsx).
import { act } from "@/lib/act";
import type { ActionResult, FixInput, SyncAnswer, SyncResult } from "@/lib/types";

async function run(tab: string, path: string, body?: unknown): Promise<ActionResult> {
  return act(path, { tab, body });
}

export async function approve(tab: string, id: number) {
  return run(tab, `/mockups/${id}/approve`);
}

// The estimated size, judged on the renders: the room becomes Ready, to approve next.
export async function sizeLooksRight(tab: string, id: number) {
  return run(tab, `/mockups/${id}/size-ok`);
}

// The blank wall compared with the photo: the AI changed nothing that matters.
export async function roomLooksRight(tab: string, id: number) {
  return run(tab, `/mockups/${id}/room-ok`);
}

export async function exclude(tab: string, id: number, reason: string) {
  return run(tab, `/mockups/${id}/exclude`, { reason });
}

export async function prepare(tab: string, id: number) {
  return run(tab, `/mockups/${id}/prepare`);
}

// Has the AI clean the room photo again: paid, where Prepare again replays the mockup's saved AI answers.
export async function newPlate(tab: string, id: number) {
  return run(tab, `/mockups/${id}/prepare`, { new_plate: true });
}

export async function prepareMany(tab: string, ids: number[]) {
  return run(tab, "/mockups/prepare", { ids });
}

// Checks Drive now; the API waits briefly for the job, so the library can say what changed.
export async function syncDrive(tab: string): Promise<SyncResult> {
  const r = await act<SyncAnswer>("/mockups/sync", { tab });
  return r.ok ? { ok: true, ...r.data } : r;
}

export async function saveFix(tab: string, id: number, fix: FixInput) {
  return run(tab, `/mockups/${id}/fix`, fix);
}

export async function setAutoPrepare(tab: string, on: boolean): Promise<ActionResult> {
  return act("/settings", { method: "PUT", tab, body: { auto_prepare: on } });
}
