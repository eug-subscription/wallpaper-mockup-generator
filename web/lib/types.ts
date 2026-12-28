// Shapes returned by the API (api/main.py). Shared by server and client components.

// GET /me: who's signed in, and the workspace they work in; for a platform admin, every one they can open.
export type WorkspaceName = { tag: string; name: string };
export type Me = {
  email: string;
  admin: boolean;
  workspace: WorkspaceName | null; // none: a platform admin with none open
  workspaces?: WorkspaceName[];
  errors?: number; // and how many errors no workspace caused are unread, for /admin
};

// GET /setup: how far a workspace's setting up has got.
export type Setup = {
  drive: boolean;
  output: boolean;
  library: boolean;
  shopify: boolean;
  photos: number;
  approved: number;
  products: number;
};

// GET /admin/workspaces, for the platform admin alone, as is everything under /admin.
export type GuidePlatform = "etsy" | "shopify";
export type AdminWorkspace = WorkspaceName &
  Setup & {
    paused: boolean;
    members: string[];
    spent_usd: number; // on AI, this month
    cap_usd: number | null; // the most it may spend in a month; null: no limit
    guides: Record<GuidePlatform, boolean>; // whether it has the template of its "How to measure your wall" image
  };

export type MockupState = "new" | "preparing" | "ready" | "needs_fix" | "excluded" | "failed";

// A record with images: its number, and its workspace's tag, which every image address carries (`w`). The browser keeps
// images for a year by their address, and two workspaces each have a product 1 (WORKSPACES_PLAN.md).
export type Tagged = { id: number; tag: string };

export type MockupSummary = Tagged & {
  name: string;
  state: MockupState;
  confidence: number | null;
  size_only: boolean; // only an estimated size keeps it from Ready: "Size looks right" settles it
  room_check: boolean; // the AI may have changed the room: "Room looks right" settles it
  issues: string[];
  plate_kind: string | null;
  approved: boolean;
  selectable: boolean;
  in_drive: boolean;
  fixed: boolean;
  excluded_by_admin: boolean;
  error: string | null;
  stopped: string | null; // why its last preparation was stopped before it changed anything (api/limits.py)
  template_version: number | null;
  prepared_at: string | null;
  // the room on its folder's review design once prepared, else the checkerboard, else the Drive photo
  thumb: "thumb_mural.jpg" | "thumb_pattern.jpg" | "thumb.jpg" | "thumb_original.jpg" | null;
  room: string | null; // the vision model's room type ("kids_room"), once prepared
  exclude_reason: string | null;
  job: string | null; // while preparing: its job's status (queued, started, scheduled: the AI service is down)
  started_at: string | null; // when it started
  retry_at: string | null; // and when a scheduled one is tried again
};

export type Stroke = { mode: "add" | "remove" | "wall"; r: number; points: [number, number][] };

export type FixInput = {
  corners?: [number, number][];
  ceiling_in?: number;
  strokes?: Stroke[];
  soft_edges?: boolean; // the wallpaper's edge soft instead of crisp; left out, it stays as it is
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
  plate_size: [number, number] | null;
  corners: [number, number][] | null;
  ceiling_in: number | null;
  files: string[];
};

export type Library = {
  counts: Record<string, number>;
  mockups: MockupSummary[];
};

// A button's press that came to nothing. `stale`: another workspace is open now; `to`: access has ended, and where to go.
export type Failed = { ok: false; error: string; stale?: boolean; to?: string };
export type ActionResult = { ok: true } | Failed;

// A Drive check from the library (worker.jobs.sync_drive's counts), or "waiting" while it's behind other jobs.
export type SyncAnswer = { status: "done" | "failed" | "waiting"; result: Record<string, number> | null };
export type SyncResult = ({ ok: true } & SyncAnswer) | Failed;

// Image URL through the web app's own proxy (app/files), versioned so a re-prepared mockup isn't cached stale.
export function fileUrl(m: Tagged & { prepared_at: string | null }, name: string): string {
  return `/files/${m.id}/${name}?w=${encodeURIComponent(m.tag)}&v=${encodeURIComponent(m.prepared_at ?? "0")}`;
}

// Products (Phase 4, api/products.py)

export type ProductStatus = "selecting" | "rendering" | "review" | "saving" | "saved" | "failed";
export type RenderStatus = "queued" | "rendering" | "done" | "failed" | "qa_failed" | "empty";
export type Decision = "pending" | "approved" | "rejected";
export type EtsyShape = "landscape" | "portrait" | "square";
export type Box = [number, number, number, number]; // x, y, w, h as shares of the photo

export type ProductSummary = Tagged & {
  sku: string;
  name: string;
  kind: "mural" | "pattern";
  status: ProductStatus;
  error: string | null;
  created_by: string;
  created_at: string | null;
  saved_at: string | null;
  cleared_at: string | null; // its images and design file were cleared (api/cleanup.py): read-only
  approved: number;
  rejected: number;
  slots: number;
  busy: number;
  drive_folder: string | null;
  drive_url: string | null;
};

// A room a slot can swap to; `try` is its preview with this product's design (Swap in the viewer), once made.
export type SwapChoice = {
  mockup_id: number;
  room_type: string | null;
  summary: string;
  thumb: string;
  prepared_at: string | null; // its images' version (fileUrl)
  try: string | null;
  failed: boolean;
};

export type SlotChoices = { choices: SwapChoice[]; total: number };

export type RenderView = {
  id: number;
  slot: number;
  need: string;
  label: string;
  mockup_id: number | null;
  room_prepared_at: string | null; // the room's preparation now: its images' version (fileUrl)
  room_type: string | null;
  crop: string | null;
  gap: boolean;
  reason: string;
  status: RenderStatus;
  version: number;
  error: string | null;
  decision: Decision;
  qa: { ok?: boolean; reasons?: string[]; fidelity?: number; coverage?: number };
  preview: string | null;
  full: string | null;
  full_failed: boolean; // its full-size view for this version failed; it can be asked for again
  frame: Box;
  plate_size: [number, number] | null;
  repeat_in: number | null;
  offset: [number, number] | null;
  mural_in: [number, number] | null;
  etsy_shape: EtsyShape | null;
  lead: boolean;
  crops: { etsy?: Box; shopify?: Box };
  enlarged: number | null; // how far the exports stretch the design, when enough to look soft
  alternatives: SwapChoice[];
  exports: Record<string, { name: string; width: number; height: number; bytes: number; drive_file_id: string | null }>;
  saved: boolean; // in Drive: it can't change any more
  to_save: boolean; // approved and not yet in Drive as both files: what the next Save uploads
};

export type ProductDetail = ProductSummary & {
  repeat_in: number | null;
  design: { subject?: string; style?: string[]; theme_tags?: string[]; folder?: string; rooms?: number };
  design_size: [number, number];
  resolution: { ppi: number; warning: string | null; level: "soft" | "close_ups" | null };
  gaps: { slot: number; label: string; empty: boolean }[];
  // the "How to measure your wall" images the shop has a template for: whether each is in Drive; null when there are none
  // (no template, or a product saved before they existed)
  guides: { etsy?: boolean; shopify?: boolean } | null;
  guides_at: number; // when a template was last replaced: in their addresses, which the browser keeps
  shops: { etsy: string; shopify: string }; // the names the workspace sells under; "" when not set
  renders: RenderView[];
  // the Shopify draft (api/shopify_draft.py); null for a product that gets none (saved before Shopify was connected)
  shopify: ProductShopify | null;
};

export type ProductShopify = {
  url: string | null; // the draft in the Shopify admin, once made
  status: string | null; // DRAFT, or ACTIVE, ARCHIVED… once it isn't a draft any more
  error: string | null; // why the last Save couldn't finish it
  pending: boolean; // Save has Shopify work left
  left_alone: boolean; // not a draft any more: the app no longer adds to it
  gone: boolean; // the finished draft was deleted in Shopify: Save makes it again
  text_problems: string[]; // what the draft's text still gets wrong by the listing rules, to put right in Shopify
};

export type DriveStatus = {
  configured: boolean;
  connected: boolean;
  scopes: string;
  email?: string;
  folder_id?: string | null;
  folder_name?: string | null;
  connected_by?: string;
  connected_at?: string | null;
};

// GET /shopify: Settings › Shopify (api/shopify_connection.py). Never the secret.
export type ShopifyModel = { id: string; title: string; handle: string; sku: string | null; url: string };
export type ShopifyModelCheck = {
  ok: boolean;
  error?: string | null;
  warnings?: string[];
  title?: string;
  sku?: string | null;
  variants?: number;
  channels?: number;
  paragraphs?: number; // the opening ones, which each draft's own replace
  last_paragraph?: string;
  fixed_starts?: string;
};
export type ShopifyStatus = {
  configured: boolean;
  connected: boolean;
  store?: string;
  shop_name?: string;
  client_id?: string;
  models?: Partial<Record<"mural" | "pattern", ShopifyModel>>;
  materials?: { id: string; name: string; url: string };
  check?: {
    ok: boolean;
    error?: string;
    missing_scopes?: string[];
    models?: Partial<Record<"mural" | "pattern", ShopifyModelCheck>>;
    materials?: { ok: boolean; error?: string | null };
  };
  checked_at?: string | null;
  connected_by?: string;
  connected_at?: string | null;
};
export type ShopifySetup = {
  store: string;
  client_id: string;
  client_secret: string;
  mural_model: string;
  pattern_model: string;
  materials: string;
};

export type ExportFormat = "webp" | "jpg";
export type AppSettings = {
  pattern_repeat_in: number;
  auto_prepare: boolean;
  export_format: ExportFormat;
  etsy_shop_name: string;
  shopify_shop_name: string;
};

// GET /library/folder: Settings › Library (api/library_folder.py)
export type DriveFolder = { id: string; name: string | null };
export type LibraryFolder = {
  folder: DriveFolder | null;
  new_folder: DriveFolder | null; // picked, and waiting to be checked, and confirmed if it replaces one
  robot: string | null; // the address to share it with
  subfolders: string[];
};
export type FolderCheck = {
  folder: DriveFolder;
  photos: Record<string, number>; // by subfolder
  outside: number; // in none of them, so never used
  prepared: number;
  leaving: number; // prepared mockups whose photo isn't in it
  waiting: boolean; // for the shop to confirm
  switched: boolean; // it's the library now
};

// GET /shopify/claims: what the shop says on every Shopify draft (api/shopify_claims.py)
export type ClaimLists = Record<"methods" | "materials" | "sustainability" | "tags", string[]>;
export type ShopifyClaims = ClaimLists & {
  tags_not_kids: string[];
  meta_ending: string;
  stock: number | null;
  guide_alt: string;
  spelling: "us" | "uk" | null;
};
export type ShopifyClaimsView = ShopifyClaims & { set: boolean };

// GET /review-designs
export type ReviewDesign = { name: string; at: number };
export type ReviewDesigns = { tag: string; most: number; pattern: ReviewDesign[]; mural: ReviewDesign[] };

// GET /admin/server (api/about.py)
export type ServerInfo = {
  version: { commit: string | null; started_at: string };
  ai: { provider: string; vision: string[]; copy: string[]; image: string; masks: string };
  disk: { total: number; free: number; folders: Record<string, number> };
  cache: { edits: number; clearing: CacheClearing | null };
};

// The last time the cached photos that rooms have too were cleared (api/saved_twice.py); null: never, or long ago
export type CacheClearing =
  | { state: "waiting" | "running" | "failed" }
  | { state: "done"; at: string; freed: number; kept: number };

// GET /about: how the app makes its products, for Settings
export type About = {
  slots: { slot: number; need: string; label: string }[];
  suits: number;
  max_per_room_type: number;
  exports: {
    etsy: Record<EtsyShape, [number, number]>;
    shopify: [number, number];
    etsy_max_bytes: number;
    quality: Record<ExportFormat, number>;
  };
  ceiling_in: number;
  ceiling_tolerance: number;
  clear_after_days: number; // a product's images and design file go this long after its last Save or change
};

// GET /library/gaps, per folder ("For murals", "For patterns"; "Universal" rooms count in both); `rows` is the
// Library's Gaps table (api/choose.py)
export type GapRow = {
  need: "rooms" | "wide" | "detail" | "person" | "pet" | "candid" | "themed" | "kids";
  slots: number[];
  have: number | null; // approved rooms that have it; null for themed rooms (that depends on the design)
  needs: number | null;
  products_short: number | null; // of the folder's latest products, those that got the next best (or none) here
};
export type FolderGaps = { rows: GapRow[]; to_review: number; not_prepared: number; products: number };
export type LibraryGaps = Record<string, FolderGaps>;

export function previewUrl(p: Tagged, name: string): string {
  return `/product-files/${p.id}/${name}?w=${encodeURIComponent(p.tag)}`;
}

// GET /costs?period= (api/costs.py): what the app spent on AI in a period.
export type CostPeriod = "month" | "last_month" | "30d" | "all";
export const COST_PERIODS: [CostPeriod, string][] = [
  ["month", "This month"],
  ["last_month", "Last month"],
  ["30d", "Last 30 days"],
  ["all", "All time"],
];
export type CostProvider = "kie" | "fal";
export type CostPurpose = "prepare" | "product" | "other" | "estimate";

export type Costs = {
  period: CostPeriod;
  first_day: string;
  last_day: string;
  total_usd: number;
  providers: Record<CostProvider, { usd: number; calls: number }>;
  bucket: "day" | "month";
  series: ({ date: string } & Record<CostProvider, number>)[];
  purposes: { purpose: CostPurpose; usd: number; calls: number }[];
  activity: { products: number; images_saved: number; mockups_prepared: number };
  // measured on recorded calls against the activity since `since`, so the estimate never skews them
  units: { per_mockup: number | null; per_product: number | null; per_image: number | null; since: string };
  estimated: { usd: number; until: string } | null; // the part of the period estimated from the cache
  // by model and image size, costliest first; each_usd is null when the price varies per call (chat)
  models: {
    provider: CostProvider;
    kind: "chat" | "image" | "segment";
    model: string;
    size: string | null;
    estimated: boolean;
    calls: number;
    usd: number;
    each_usd: number | null;
  }[];
  recording_since: string;
};

// GET /admin/costs?period=: every workspace's spending side by side
export type Spending = {
  total_usd: number;
  calls: number;
  providers: Record<CostProvider, number>;
  purposes: Record<CostPurpose, number>;
};
export type AdminCosts = {
  period: CostPeriod;
  first_day: string;
  last_day: string;
  workspaces: (WorkspaceName & Spending)[];
  total: Spending;
  balance: { credits: number; usd: number } | null; // kie.ai's whole account; null when it can't be read
};

// The errors under the bell in the top bar (API GET /alerts, api/alerts.py).
export type AlertItem = {
  id: number;
  kind: "job" | "api" | "web" | "stuck" | "disk" | "limit";
  title: string;
  message: string;
  link: string | null;
  count: number;
  first_at: string;
  last_at: string;
  seen: boolean;
};

export type AlertList = { unread: number; alerts: AlertItem[] };

// GET /admin/errors: every workspace's in full, and the server's own (no workspace, a negative id).
export type AdminError = AlertItem & { detail: string; workspace: WorkspaceName | null };
export type AdminErrors = { unread: number; errors: AdminError[] }; // unread: of the server's own
