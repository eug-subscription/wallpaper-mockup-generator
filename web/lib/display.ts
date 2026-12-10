// How a mockup is named on screen: its room type once prepared, else its Drive file name, and its Drive folder
// ("For murals" or "For patterns", owner, 8 Dec 2026), which says which designs it's used for.

export type Kind = "murals" | "patterns";

export function kindOf(name: string): Kind | null {
  const folder = name.split("/")[0].toLowerCase();
  return folder === "for murals" ? "murals" : folder === "for patterns" ? "patterns" : null;
}

export const KIND_LABEL: Record<Kind, string> = { murals: "Mural", patterns: "Pattern" };

export function fileName(name: string): string {
  return name.split("/").pop() ?? name;
}

export function title(m: { name: string; room: string | null }): string {
  if (!m.room || m.room.toLowerCase() === "none") return fileName(m.name); // "none": not a room
  const words = m.room.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}
