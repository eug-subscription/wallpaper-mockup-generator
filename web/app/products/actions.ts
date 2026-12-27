"use server";
// Review actions, run on the server with the internal API token. `tab`: the workspace the page was opened in
// (lib/tab.tsx).
import { act } from "@/lib/act";
import type { ActionResult, Box, Decision, EtsyShape, SlotChoices } from "@/lib/types";

async function post(tab: string, path: string, body?: unknown): Promise<ActionResult> {
  return act(path, { tab, body });
}

export async function decide(tab: string, renderId: number, decision: Decision) {
  return post(tab, `/renders/${renderId}/decision`, { decision });
}

export async function swap(tab: string, renderId: number, mockupId: number) {
  return post(tab, `/renders/${renderId}/swap`, { mockup_id: mockupId });
}

// Swap's candidate rooms for a slot: the best 5, or every one (Show more). Null when the API can't answer.
export async function slotChoices(tab: string, renderId: number, all: boolean): Promise<SlotChoices | null> {
  const path = `/renders/${renderId}/choices${all ? "?all=true" : ""}`;
  const r = await act<SlotChoices>(path, { method: "GET", tab, refreshes: false });
  return r.ok ? r.data : null;
}

// Make candidate rooms' previews with the design (the slot doesn't change, so the page needn't refresh).
export async function tryRooms(tab: string, renderId: number, mockupIds: number[]): Promise<ActionResult> {
  return act(`/renders/${renderId}/try`, { tab, body: { mockup_ids: mockupIds }, refreshes: false });
}

export async function moveMural(tab: string, renderId: number, offset: [number, number]) {
  return post(tab, `/renders/${renderId}/adjust`, { offset });
}

export async function setRepeat(tab: string, renderId: number, repeatIn: number) {
  return post(tab, `/renders/${renderId}/adjust`, { repeat_in: repeatIn });
}

export async function setEtsyShape(tab: string, renderId: number, shape: EtsyShape) {
  return post(tab, `/renders/${renderId}/adjust`, { etsy_shape: shape });
}

export async function moveCrop(tab: string, renderId: number, platform: "etsy" | "shopify", box: Pick<Box, 0 | 1>) {
  return post(tab, `/renders/${renderId}/adjust`, { crop: { platform, x: box[0], y: box[1] } });
}

export async function requestFull(tab: string, renderId: number) {
  return post(tab, `/renders/${renderId}/full`);
}

export async function approveAll(tab: string, productId: number) {
  return post(tab, `/products/${productId}/approve-all`);
}

export async function saveToDrive(tab: string, productId: number) {
  return post(tab, `/products/${productId}/save`);
}

export async function retryPicking(tab: string, productId: number) {
  return post(tab, `/products/${productId}/retry`);
}

export async function rename(tab: string, productId: number, sku: string, name: string) {
  return post(tab, `/products/${productId}/rename`, { sku, name });
}
