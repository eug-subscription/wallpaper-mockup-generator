// Sizes are inches internally; the UI shows cm alongside (CLAUDE.md non-negotiable 6).
export function inCm(inches: number, digits = 1): string {
  const r = (v: number) => Number(v.toFixed(digits)).toString();
  return `${r(inches)} in (${r(inches * 2.54)} cm)`;
}

// Resolution warning thresholds, as api/products.py (calibrated on the 22 approved rooms, 9 Dec 2026).
export const MIN_PPI = 40;
export const CLOSE_UP_PPI = 90;
export const MURAL_HEIGHT_IN = 96;

export function resolutionWarning(ppi: number): string | null {
  if (ppi < MIN_PPI) return `Low resolution: ${Math.round(ppi)} px per inch. Renders will look soft; ${MIN_PPI}+ is needed.`;
  if (ppi < CLOSE_UP_PPI)
    return `${Math.round(ppi)} px per inch: room shots will be sharp, close-ups a little soft (${CLOSE_UP_PPI}+ is ideal).`;
  return null;
}
