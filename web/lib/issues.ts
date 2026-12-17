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

// Written for someone who has never seen the app's insides: what's wrong in the picture, then what to press. No model
// names, no "plate", "mask" or "scale" (owner, 15 Dec 2026: "clear for any ops").
const DRAG_CORNERS =
  "In the fixer, choose Corners and drag them to where the wall meets the ceiling and the floor, even outside the photo.";

export const ISSUES: Record<string, Issue> = {
  not_a_room: { label: "Not a room", detail: "The AI doesn’t see a room in this photo." },
  no_wall: { label: "No wall found", detail: "The app couldn’t find a wall for wallpaper." },
  geometry_implausible: {
    label: "Wall shape looks wrong",
    detail: "The ceiling and floor lines the app found don’t make a real wall.",
    fix: DRAG_CORNERS,
  },
  plate_changed_room: {
    label: "AI may have changed the room",
    detail: "While removing the old wallpaper, the AI may have changed something else in the photo.",
    fix: "Compare Blank wall with Original photo. If something is different, press Redo blank wall or exclude the room.",
  },
  plate_failed: {
    label: "Blank wall not made",
    detail: "The AI didn’t answer, so the original photo is used as it is.",
    fix: "Press Prepare again.",
  },
  key_failed: {
    label: "Wallpaper edges may be wrong",
    detail: "The AI couldn’t mark the wall reliably, so a rougher method was used.",
    fix: "In the fixer, use Brush wall in or Brush wall out where the edge is wrong.",
  },
  edge_leak: {
    label: "Old wall still showing",
    detail: "Some of the old wall shows next to the wallpaper.",
    fix: "In the fixer, use Brush wall in where it shows.",
  },
  edge_sliver: {
    label: "Thin strip at the edge",
    detail: "A thin line along the wallpaper’s edge isn’t part of this wall, such as a strip of the next one.",
    fix: "In the fixer, use Brush wall out along it.",
  },
  surfaces_missing: {
    label: "A wall has no wallpaper",
    detail: "At least one wall or panel that should have wallpaper is still plain.",
    fix: "In the fixer, use Brush wall in on it.",
  },
  two_walls: { label: "Only one wall done", detail: "The photo shows more than one wall, but only one has wallpaper." },
  scale_unknown: {
    label: "Size unknown",
    detail: "Nothing in the photo shows how big the wall is, so designs could be any size.",
    fix: DRAG_CORNERS,
  },
  scale_uncertain: {
    label: "Size is uncertain",
    detail: "Two ways of measuring the wall disagree by more than 25%.",
  },
  wall_too_tall: {
    label: "Wall too tall",
    detail: "The wall comes out taller than its ceiling, so designs would look too small.",
    fix: DRAG_CORNERS,
  },
  small_wall: { label: "Little wall to see", detail: "The wallpaper covers less than 12% of the photo." },
  weak_wall_mask: { label: "Wall hard to find", detail: "Check the wallpaper’s edges: the app wasn’t sure about them." },
  ceiling_not_visible: {
    label: "Top of the wall hidden",
    detail: "The photo doesn’t show where the wall meets the ceiling, so its size is estimated.",
  },
  floor_not_visible: {
    label: "Bottom of the wall hidden",
    detail: "The photo doesn’t show where the wall meets the floor, so its size is estimated.",
  },
  low_line_support: {
    label: "Wall line partly hidden",
    detail: "Only a little of the ceiling or floor line shows, so the wall’s size may be slightly off.",
  },
  ceiling_estimated: {
    label: "Ceiling height estimated",
    detail: "The AI thinks this ceiling isn’t the usual 8 ft, and used its own estimate.",
  },
  framed_area: { label: "Only part of the wall", detail: "The wallpaper goes inside a frame or panel, or above panelling." },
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

// The same check on a wall that was plain already: there was no wallpaper to remove, the AI only made a sharper copy of
// the photo (owner, 17 Dec 2026). Or it has no copy to compare, as the AI kept changing the photo's shape.
const CHANGED_ROOM: Record<string, Partial<Issue>> = {
  upscaled: {
    detail:
      "The wall was already plain, so the AI only made a sharper copy of the photo. Something in the copy may be different.",
  },
  original: {
    detail: "The AI kept changing the photo’s shape, so the original photo is used as it is.",
    fix: "Press Redo blank wall to try again, or exclude the room.",
  },
};

export function issueHelp(code: string, plateKind: string | null): Issue | undefined {
  const issue = ISSUES[code];
  return issue && code === "plate_changed_room" ? { ...issue, ...CHANGED_ROOM[plateKind ?? ""] } : issue;
}

export function issueLabel(code: string): string {
  return ISSUES[code]?.label ?? code.replaceAll("_", " ");
}

export function inchesText(inches: number): string {
  const ft = Math.floor(inches / 12);
  const rest = Math.round(inches - ft * 12);
  return `${rest === 12 ? ft + 1 : ft} ft ${rest === 12 ? 0 : rest} in · ${Math.round(inches * 2.54)} cm`;
}
