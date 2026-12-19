"use server";
// Settings actions: the Drive connection (HANDOVER §9) and the defaults, run on the server with the internal API token.
import { refresh } from "next/cache";
import { api, ApiError } from "@/lib/api";
import type { ActionResult, ExportFormat, ShopifySetup } from "@/lib/types";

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

// The repeat a new pattern starts with (and what a pattern without one uses).
export async function setPatternRepeat(inches: number): Promise<ActionResult> {
  try {
    await api("/settings", { method: "PUT", body: JSON.stringify({ pattern_repeat_in: inches }) });
  } catch (e) {
    return failed(e);
  }
  return { ok: true };
}

// The format the next files are saved to Drive in.
export async function setExportFormat(format: ExportFormat): Promise<ActionResult> {
  try {
    await api("/settings", { method: "PUT", body: JSON.stringify({ export_format: format }) });
  } catch (e) {
    return failed(e);
  }
  return { ok: true };
}

// Settings › Shopify (SHOPIFY_PLAN.md): saved only once the API's Check reaches the store and finds both model
// products and the materials guide. The secret goes to the API and is never sent back.
export async function saveShopify(setup: ShopifySetup): Promise<ActionResult> {
  try {
    await api("/shopify", { method: "PUT", body: JSON.stringify(setup) });
  } catch (e) {
    return failed(e);
  }
  refresh();
  return { ok: true };
}

export async function checkShopify(): Promise<ActionResult> {
  try {
    await api("/shopify/check", { method: "POST" });
  } catch (e) {
    return failed(e);
  }
  refresh();
  return { ok: true };
}

export async function disconnectShopify(): Promise<ActionResult> {
  try {
    await api("/shopify", { method: "DELETE" });
  } catch (e) {
    return failed(e);
  }
  refresh();
  return { ok: true };
}
