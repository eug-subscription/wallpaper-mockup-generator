// Sizes are inches internally; the UI shows cm alongside (CLAUDE.md non-negotiable 6).
export function inCm(inches: number, digits = 1): string {
  const r = (v: number) => Number(v.toFixed(digits)).toString();
  return `${r(inches)} in (${r(inches * 2.54)} cm)`;
}

// A NumberField sends NaN, not null, when its text is emptied (react-stately), so `v ?? fallback` never applied and
// the screens showed "NaN in" (codebase review W1, 11 Dec 2026).
export function numberOr(v: number | null | undefined, fallback: number): number {
  return v == null || Number.isNaN(v) ? fallback : v;
}

// Resolution warning thresholds, as api/products.py (which explains the calibration, 9 Dec 2026). Patterns: design
// px per inch at the repeat. Murals: px per inch when the mural covers a typical mural wall (128 × 100 in).
export const PATTERN_ROOM_PPI = 32;
export const PATTERN_CLOSE_UP_PPI = 43;
export const MURAL_WALL_IN = [128, 100] as const;
export const MURAL_ROOM_PPI = 17;
export const MURAL_CLOSE_UP_PPI = 26;

// Worded in the file's own pixels, against the size needed (owner, 9 Dec 2026).
export function resolutionWarning(kind: "pattern" | "mural", size: [number, number], repeatIn: number): string | null {
  const [w, h] = size;
  const [px, side, inches, low, close] =
    kind === "pattern"
      ? [w, "wide", repeatIn, PATTERN_ROOM_PPI, PATTERN_CLOSE_UP_PPI]
      : [h, "high", Math.max(MURAL_WALL_IN[1], (MURAL_WALL_IN[0] * h) / w), MURAL_ROOM_PPI, MURAL_CLOSE_UP_PPI];
  const ppi = px / inches;
  if (ppi < low) {
    const needs = kind === "pattern" ? "this repeat needs" : "a mural needs";
    return `Renders will look soft: the design is ${px} px ${side}, and ${needs} at least ${Math.ceil(low * inches)} px.`;
  }
  if (ppi < close)
    return `Close-ups will look a little soft (room shots are fine): the design is ${px} px ${side}; ${Math.ceil(close * inches)} px keeps them sharp.`;
  return null;
}
