// Plain-English labels for preparation issues (RENDER_ENGINE §3.7, §5) and mockup states (HANDOVER §5.4).
import type { MockupState } from "./types";

export const STATE_LABEL: Record<MockupState, string> = {
  new: "Not prepared",
  preparing: "Preparing",
  ready: "Ready",
  needs_fix: "Needs a fix",
  excluded: "Excluded",
  failed: "Failed",
};

export const STATE_COLOR: Record<MockupState, "default" | "accent" | "success" | "warning" | "danger"> = {
  new: "default",
  preparing: "accent",
  ready: "success",
  needs_fix: "warning",
  excluded: "danger",
  failed: "danger",
};

type Issue = { label: string; detail: string; fix?: string };

export const ISSUES: Record<string, Issue> = {
  not_a_room: { label: "Not a room", detail: "The vision model says this isn't a room photo." },
  no_wall: { label: "No wall found", detail: "SAM found no wall to paper." },
  geometry_implausible: {
    label: "Odd geometry",
    detail: "The ceiling and floor lines don't make a believable wall.",
    fix: "Drag the four corners to the wall's corners.",
  },
  plate_changed_room: {
    label: "Plate changed the room",
    detail: "The AI-cleaned room photo differs from the original outside the wall, so it can't be trusted.",
    fix: "Press New plate to have the AI clean the photo again, or exclude it. Prepare again reuses the same plate.",
  },
  plate_failed: { label: "Plate failed", detail: "The AI upscale failed; the original photo is used." },
  key_failed: {
    label: "Wall mask failed its check",
    detail: "The AI key-colour mask didn't pass, so a rougher colour mask is used.",
    fix: "Brush wall in or out where the mask is wrong.",
  },
  edge_leak: {
    label: "Old wall at the edge",
    detail: "Some of the old wall would still show next to the paper.",
    fix: "Brush wall in where it shows.",
  },
  edge_sliver: {
    label: "Strip along the edge",
    detail: "A thin line along the paper's edge doesn't belong to the wall, such as a strip of the next wall.",
    fix: "Brush it out (or in) along the edge.",
  },
  surfaces_missing: {
    label: "Surface not papered",
    detail: "Fewer surfaces got paper than the vision model listed.",
    fix: "Brush wall in on the missing surface.",
  },
  two_walls: { label: "Two walls", detail: "The fallback mask papers one wall only." },
  scale_unknown: {
    label: "Scale unknown",
    detail: "Ceiling or floor is out of frame and there's no width estimate.",
    fix: "Drag the corners to ceiling and floor, and set the ceiling height.",
  },
  scale_uncertain: {
    label: "Scale uncertain",
    detail: "The ceiling-based scale and the furniture-based estimate disagree by more than 25%.",
    fix: "Set the ceiling height if you know it.",
  },
  wall_too_tall: {
    label: "Wall too tall",
    detail: "At the estimated scale the wall is taller than its ceiling, so designs would show too small.",
    fix: "Drag the corners to where the wall meets the ceiling and the floor, even outside the photo.",
  },
  small_wall: { label: "Small wall", detail: "The wallpaper covers under 12% of the photo." },
  weak_wall_mask: { label: "Weak wall mask", detail: "SAM wasn't confident about the wall." },
  ceiling_not_visible: { label: "Ceiling out of frame", detail: "Scale comes from the width estimate." },
  floor_not_visible: { label: "Floor out of frame", detail: "Scale comes from the width estimate." },
  low_line_support: { label: "Weak ceiling or floor line", detail: "Few columns agree on the line." },
  ceiling_estimated: { label: "Ceiling estimated", detail: "The vision model's ceiling height replaced 8 ft." },
  framed_area: { label: "Framed area", detail: "The paper goes inside a frame, panel or above wainscoting." },
};

// Issues that keep a mockup out of Ready whatever its confidence (engine/prep/pipeline.py BLOCKING).
export const BLOCKING = new Set([
  "not_a_room",
  "no_wall",
  "geometry_implausible",
  "plate_changed_room",
  "scale_unknown",
  "key_failed",
  "edge_leak",
  "edge_sliver",
  "surfaces_missing",
]);

export function issueLabel(code: string): string {
  return ISSUES[code]?.label ?? code.replaceAll("_", " ");
}

export function inchesText(inches: number): string {
  const ft = Math.floor(inches / 12);
  const rest = Math.round(inches - ft * 12);
  return `${rest === 12 ? ft + 1 : ft} ft ${rest === 12 ? 0 : rest} in · ${Math.round(inches * 2.54)} cm`;
}
