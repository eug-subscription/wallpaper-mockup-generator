"use server";
// Review actions, run on the server with the internal API token.
import { refresh } from "next/cache";
import { api, ApiError } from "@/lib/api";
import type { ActionResult, Box, Decision, EtsyShape, SlotChoices } from "@/lib/types";

async function post(path: string, body?: unknown): Promise<ActionResult> {
  try {
    await api(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });
  } catch (e) {
    return { ok: false, error: e instanceof ApiError ? e.message : "The API isn't reachable." };
  }
  refresh();
  return { ok: true };
}

export async function decide(renderId: number, decision: Decision) {
  return post(`/renders/${renderId}/decision`, { decision });
}

export async function swap(renderId: number, mockupId: number) {
  return post(`/renders/${renderId}/swap`, { mockup_id: mockupId });
}

// Swap's candidate rooms for a slot: the best 5, or every one (Show more). Null when the API can't answer.
export async function slotChoices(renderId: number, all: boolean): Promise<SlotChoices | null> {
  try {
    return await api<SlotChoices>(`/renders/${renderId}/choices${all ? "?all=true" : ""}`);
  } catch {
    return null;
  }
}

// Make candidate rooms' previews with the design (the slot doesn't change, so the page needn't refresh).
export async function tryRooms(renderId: number, mockupIds: number[]): Promise<ActionResult> {
  try {
    await api(`/renders/${renderId}/try`, { method: "POST", body: JSON.stringify({ mockup_ids: mockupIds }) });
  } catch (e) {
    return { ok: false, error: e instanceof ApiError ? e.message : "The API isn't reachable." };
  }
  return { ok: true };
}

export async function moveMural(renderId: number, offset: [number, number]) {
  return post(`/renders/${renderId}/adjust`, { offset });
}

export async function setRepeat(renderId: number, repeatIn: number) {
  return post(`/renders/${renderId}/adjust`, { repeat_in: repeatIn });
}

export async function setEtsyShape(renderId: number, shape: EtsyShape) {
  return post(`/renders/${renderId}/adjust`, { etsy_shape: shape });
}

export async function moveCrop(renderId: number, platform: "etsy" | "shopify", box: Pick<Box, 0 | 1>) {
  return post(`/renders/${renderId}/adjust`, { crop: { platform, x: box[0], y: box[1] } });
}

export async function requestFull(renderId: number) {
  return post(`/renders/${renderId}/full`);
}

export async function approveAll(productId: number) {
  return post(`/products/${productId}/approve-all`);
}

export async function saveToDrive(productId: number) {
  return post(`/products/${productId}/save`);
}

export async function retryPicking(productId: number) {
  return post(`/products/${productId}/retry`);
}

export async function rename(productId: number, sku: string, name: string) {
  return post(`/products/${productId}/rename`, { sku, name });
}
