// Shapes returned by the API (api/main.py). Shared by server and client components.

export type MockupState = "new" | "preparing" | "ready" | "needs_fix" | "excluded" | "failed";

export type MockupSummary = {
  id: number;
  name: string;
  state: MockupState;
  confidence: number | null;
  issues: string[];
  plate_kind: string | null;
  approved: boolean;
  selectable: boolean;
  in_drive: boolean;
  fixed: boolean;
  excluded_by_admin: boolean;
  error: string | null;
  template_version: number | null;
  prepared_at: string | null;
  thumb: "thumb.jpg" | "thumb_original.jpg" | null; // checkerboard once prepared, else the photo
  room: string | null; // the vision model's room type ("kids_room"), once prepared
};

export type Stroke = { mode: "add" | "remove" | "wall"; r: number; points: [number, number][] };

export type FixInput = {
  corners?: [number, number][];
  ceiling_in?: number;
  strokes?: Stroke[];
  reset?: boolean;
};

export type MockupDetail = MockupSummary & {
  drive_file_id: string;
  width: number | null;
  height: number | null;
  descriptor: Record<string, unknown>;
  metrics: Record<string, unknown>;
  fix: FixInput | null;
  fixed_by: string | null;
  fixed_at: string | null;
  approved_by: string | null;
  approved_at: string | null;
  excluded_by: string | null;
  exclude_reason: string | null;
  plate_size: [number, number] | null;
  corners: [number, number][] | null;
  ceiling_in: number | null;
  files: string[];
  job: string | null;
};

export type Library = {
  counts: Record<string, number>;
  mockups: MockupSummary[];
};

export type ActionResult = { ok: true } | { ok: false; error: string };

// Image URL through the web app's own proxy (app/files), versioned so a re-prepared mockup isn't cached stale.
export function fileUrl(m: { id: number; prepared_at: string | null }, name: string): string {
  return `/files/${m.id}/${name}?v=${encodeURIComponent(m.prepared_at ?? "0")}`;
}
