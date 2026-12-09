// Sizes are inches internally; the UI shows cm alongside (CLAUDE.md non-negotiable 6).
export function inCm(inches: number, digits = 1): string {
  const r = (v: number) => Number(v.toFixed(digits)).toString();
  return `${r(inches)} in (${r(inches * 2.54)} cm)`;
}

// Resolution warning thresholds, as api/products.py (calibrated on the 22 approved rooms, 9 Dec 2026).
export const MIN_PPI = 40;
export const CLOSE_UP_PPI = 90;
export const MURAL_HEIGHT_IN = 96;

// Worded in the file's own pixels, against the size needed (owner, 9 Dec 2026).
export function resolutionWarning(kind: "pattern" | "mural", size: [number, number], repeatIn: number): string | null {
  const [px, side, inches] = kind === "pattern" ? [size[0], "wide", repeatIn] : [size[1], "high", MURAL_HEIGHT_IN];
  const ppi = px / inches;
  if (ppi < MIN_PPI) {
    const needs = kind === "pattern" ? "this repeat needs" : "a mural needs";
    return `Renders will look soft: the design is ${px} px ${side}, and ${needs} at least ${Math.ceil(MIN_PPI * inches)} px.`;
  }
  if (ppi < CLOSE_UP_PPI)
    return `Close-ups will look a little soft (room shots are fine): the design is ${px} px ${side}; ${Math.ceil(CLOSE_UP_PPI * inches)} px keeps them sharp.`;
  return null;
}
