"use server";
// Settings actions, run on the server with the internal API token: the workspace's connections, folders and defaults.
// `tab`: the workspace the page was opened in (lib/tab.tsx).
import { act } from "@/lib/act";
import type {
  ActionResult,
  ClaimLists,
  ExportFormat,
  Failed,
  FolderCheck,
  ShopifyClaims,
  ShopifySetup,
} from "@/lib/types";

// A short-lived drive.file access token for Google Picker in this browser.
export async function pickerToken(tab: string): Promise<{ ok: true; token: string } | Failed> {
  const r = await act<{ access_token: string }>("/drive/token", { tab, refreshes: false });
  return r.ok ? { ok: true, token: r.data.access_token } : r;
}

export async function setFolder(tab: string, folderId: string): Promise<ActionResult> {
  return act("/drive/folder", { tab, body: { folder_id: folderId } });
}

export async function disconnect(tab: string): Promise<ActionResult> {
  return act("/drive", { method: "DELETE", tab });
}

// The library folder (api/library_folder.py): picked, checked, and confirmed when it replaces one.
export async function pickLibrary(tab: string, folderId: string): Promise<ActionResult> {
  return act("/library/folder", { tab, body: { folder_id: folderId } });
}

export async function forgetPicked(tab: string): Promise<ActionResult> {
  return act("/library/folder", { method: "DELETE", tab });
}

export async function checkLibrary(tab: string) {
  return act<FolderCheck>("/library/check", { tab });
}

export async function confirmLibrary(tab: string, folderId: string, leaving: number) {
  return act<FolderCheck>("/library/confirm", { tab, body: { folder_id: folderId, leaving } });
}

export async function removeReviewDesign(tab: string, kind: "pattern" | "mural", name: string): Promise<ActionResult> {
  return act(`/review-designs/${kind}/${encodeURIComponent(name)}`, { method: "DELETE", tab });
}

// The names the workspace sells under, on the review screen's guides.
export async function setShopName(tab: string, shop: "etsy" | "shopify", name: string): Promise<ActionResult> {
  return act("/settings", { method: "PUT", tab, body: { [`${shop}_shop_name`]: name } });
}

// The repeat a new pattern starts with (and what a pattern without one uses).
export async function setPatternRepeat(tab: string, inches: number): Promise<ActionResult> {
  return act("/settings", { method: "PUT", tab, body: { pattern_repeat_in: inches }, refreshes: false });
}

// The format the next files are saved to Drive in.
export async function setExportFormat(tab: string, format: ExportFormat): Promise<ActionResult> {
  return act("/settings", { method: "PUT", tab, body: { export_format: format }, refreshes: false });
}

// Settings › Shopify (SHOPIFY_PLAN.md): saved only once the API's Check reaches the store and finds both model
// products and the materials guide. The secret goes to the API and is never sent back.
export async function saveShopify(tab: string, setup: ShopifySetup): Promise<ActionResult> {
  return act("/shopify", { method: "PUT", tab, body: setup });
}

export async function checkShopify(tab: string): Promise<ActionResult> {
  return act("/shopify/check", { tab });
}

export async function disconnectShopify(tab: string): Promise<ActionResult> {
  return act("/shopify", { method: "DELETE", tab });
}

// What the store has to choose from, for what the shop says on every draft; and that, saved.
export async function shopifyLists(tab: string) {
  return act<ClaimLists>("/shopify/lists", { method: "GET", tab, refreshes: false });
}

export async function saveClaims(tab: string, claims: ShopifyClaims): Promise<ActionResult> {
  return act("/shopify/claims", { method: "PUT", tab, body: claims });
}
