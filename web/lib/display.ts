// How a mockup is named on screen: its room type once prepared, else its Drive file name, and its Drive folder
// ("For murals" or "For patterns", owner, 8 Dec 2026, or "Universal" for both, 16 Dec 2026), which says which designs
// it's used for. Matched whatever the capitals, as api/choose.py does.

export type Kind = "murals" | "patterns";
export type MockupKind = Kind | "universal";

const FOLDERS: Record<string, MockupKind> = {
  "for murals": "murals",
  "for patterns": "patterns",
  universal: "universal",
};

export function kindOf(name: string): MockupKind | null {
  return name.includes("/") ? (FOLDERS[name.split("/")[0].toLowerCase()] ?? null) : null;
}

export function usedFor(name: string, kind: Kind): boolean {
  const k = kindOf(name);
  return k === kind || k === "universal";
}

export const PREP_COST = 0.15; // dollars per preparation, roughly: the AI calls (HANDOVER §12)

// About what preparing `n` photos costs.
export function prepCost(n: number): string {
  const d = n * PREP_COST;
  return d < 1 ? `$${d.toFixed(2)}` : `$${Math.round(d)}`;
}

export const KIND_LABEL: Record<MockupKind, string> = { murals: "Mural", patterns: "Pattern", universal: "Universal" };

// Dates and times are shown in the shop's time zone: pages are drawn first on the server (UTC), then in the browser,
// and without a zone the two disagree under British Summer Time (an hour apart, and React reports a mismatch).
export const TIME_ZONE = "Europe/London";

export function fileName(name: string): string {
  return name.split("/").pop() ?? name;
}

// "in 5 min", or "shortly" for under a minute away: when a preparation waiting for the AI service is tried again.
export function timeUntil(iso: string | null): string {
  const min = iso ? Math.round((Date.parse(iso) - Date.now()) / 60000) : 0;
  return min > 0 ? `in ${min} min` : "shortly";
}

export function title(m: { name: string; room: string | null }): string {
  if (!m.room || m.room.toLowerCase() === "none") return fileName(m.name); // "none": not a room
  const words = m.room.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}
