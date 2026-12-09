"use server";
// Drive connection actions (HANDOVER §9), run on the server with the internal API token.
import { refresh } from "next/cache";
import { api, ApiError } from "@/lib/api";
import type { ActionResult } from "@/lib/types";

function failed(e: unknown): { ok: false; error: string } {
  return { ok: false, error: e instanceof ApiError ? e.message : "The API isn't reachable." };
}

// A short-lived drive.file access token for Google Picker in this browser.
export async function pickerToken(): Promise<{ ok: true; token: string } | { ok: false; error: string }> {
  try {
    const { access_token } = await api<{ access_token: string }>("/drive/token", { method: "POST" });
    return { ok: true, token: access_token };
  } catch (e) {
    return failed(e);
  }
}

export async function setFolder(folderId: string): Promise<ActionResult> {
  try {
    await api("/drive/folder", { method: "POST", body: JSON.stringify({ folder_id: folderId }) });
  } catch (e) {
    return failed(e);
  }
  refresh();
  return { ok: true };
}

export async function disconnect(): Promise<ActionResult> {
  try {
    await api("/drive", { method: "DELETE" });
  } catch (e) {
    return failed(e);
  }
  refresh();
  return { ok: true };
}
