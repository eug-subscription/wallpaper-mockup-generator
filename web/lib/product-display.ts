// Labels and colours for products and their slots.
import { TIME_ZONE } from "./display";
import type { Decision, ProductStatus, RenderStatus } from "./types";

type Color = "default" | "accent" | "success" | "warning" | "danger";

export const PRODUCT_LABEL: Record<ProductStatus, string> = {
  selecting: "Picking rooms",
  rendering: "Rendering",
  review: "In review",
  saving: "Saving to Drive",
  saved: "Saved",
  failed: "Failed",
};

export const PRODUCT_COLOR: Record<ProductStatus, Color> = {
  selecting: "accent",
  rendering: "accent",
  review: "warning",
  saving: "accent",
  saved: "success",
  failed: "danger",
};

// A product cleared without a Save (api/cleanup.py) is no longer in review: "Cleared". A saved one stays "Saved".
type Shown = { status: ProductStatus; cleared_at: string | null };
const unsavedClear = (p: Shown) => p.cleared_at !== null && p.status !== "saved";
export const productLabel = (p: Shown): string => (unsavedClear(p) ? "Cleared" : PRODUCT_LABEL[p.status]);
export const productColor = (p: Shown): Color => (unsavedClear(p) ? "default" : PRODUCT_COLOR[p.status]);

// The Products page's List | Grid choice, kept in a cookie so the page renders it straight away
export const PRODUCTS_VIEW_COOKIE = "products_view";

export const RENDER_LABEL: Record<RenderStatus, string> = {
  queued: "Waiting",
  rendering: "Rendering",
  done: "Rendered",
  failed: "Render failed",
  qa_failed: "QA failed",
  empty: "No room",
};

export const DECISION_COLOR: Record<Decision, Color> = { pending: "default", approved: "success", rejected: "danger" };

const ROOMS: Record<string, string> = {
  living: "Living room",
  dining: "Dining room",
  kids: "Kids' room",
  hall: "Hallway",
  other: "Room",
};

export function roomLabel(type: string | null): string {
  if (!type) return "Room";
  return ROOMS[type] ?? type.charAt(0).toUpperCase() + type.slice(1);
}

export const QA_LABEL: Record<string, string> = {
  design_fidelity: "the design didn't survive the render",
  low_coverage: "too little wallpaper in view",
  clipping: "blown-out or crushed wallpaper",
  scale: "the repeat measured off scale",
};

export function day(iso: string | null): string {
  if (!iso) return "";
  return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: TIME_ZONE });
}

export function when(iso: string | null): string {
  if (!iso) return "";
  return new Date(iso).toLocaleString("en-GB", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: TIME_ZONE,
  });
}
