"use client";
import {
  ArrowRightArrowLeft,
  ArrowsExpandHorizontal,
  ArrowUpRightFromSquare,
  CircleInfo,
  Crop,
  Hand,
  Pencil,
  TriangleExclamation,
} from "@gravity-ui/icons";
import { ActionBar, Loader, TextShimmer } from "@heroui-pro/react";
import { Alert, Breadcrumbs, Button, Card, Chip, Modal, Separator, Skeleton, Tooltip } from "@heroui/react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AutoRefresh } from "@/lib/auto-refresh";
import { TIME_ZONE } from "@/lib/display";
import { QA_LABEL, RENDER_LABEL, productColor, productLabel, roomLabel } from "@/lib/product-display";
import { useTab } from "@/lib/tab";
import { previewUrl, type DriveStatus, type ProductDetail, type RenderView, type Tagged } from "@/lib/types";
import { inCm } from "@/lib/units";
import { approveAll, decide, requestFull, retryPicking, saveToDrive } from "../actions";
import { RenameDialog } from "./rename-dialog";
import { SlotMedia } from "./slot-media";
import { Hover } from "@/lib/hover";
import { OneLine } from "@/lib/one-line";
import { BUSY, DecisionChip, SlotChips, Tool, ToolDialog, type ToolName, useAction } from "./slot-tools";
import { type Frame, Viewer } from "./viewer";

const SLOTS = 10;
const GUIDES = [
  { platform: "etsy", label: "Etsy" },
  { platform: "shopify", label: "Shopify" },
] as const;
const RESOLUTION_LABEL = { soft: "Low resolution", close_ups: "Soft close-ups" };

export function ReviewView({ product: p, drive }: { product: ProductDetail; drive: DriveStatus }) {
  const { pending, error, run, tab } = useAction();
  // full-size views asked for, as "id:version": a new version, or one that came or failed, isn't waited for (it used
  // to be kept by id alone, so the card's button and the page's refresh could wait for good)
  const [waitingFull, setWaitingFull] = useState<string[]>([]);
  const waitsFull = (r: RenderView) => waitingFull.includes(`${r.id}:${r.version}`) && !r.full && !r.full_failed;
  // the render open in the viewer, and what it opens on: an export's frame, or Swap
  const [viewing, setViewing] = useState<{ id: number; open?: Frame | "swap" } | null>(null);
  const [tool, setTool] = useState<{ id: number; name: ToolName } | null>(null);
  const [renaming, setRenaming] = useState(false);
  const busy = p.renders.some((r) => BUSY.has(r.status));
  const waiting = p.renders.some(waitsFull);
  const live = ["selecting", "rendering", "saving"].includes(p.status) || busy || waiting;
  // after Save too: the images not yet in Drive can still change, and be saved into the same folder
  // cleared after 30 days (api/cleanup.py): its images and design file are gone, so it's read-only
  const cleared = p.cleared_at !== null;
  const editable = (p.status === "rendering" || p.status === "review" || p.status === "saved") && !cleared;
  // the SKU and name make the Drive folder's name, so they're fixed once Save has made it
  const renamable = (p.status === "selecting" || editable) && !p.drive_folder;
  const rooms = p.renders.filter((r) => r.status !== "empty").length;
  const rendered = p.renders.filter((r) => r.status === "done" || r.status === "qa_failed").length;
  const approved = p.renders.filter((r) => r.decision === "approved").length;
  const toApprove = p.renders.filter((r) => r.status === "done" && r.decision === "pending").length;
  // an image with one of its two files in Drive (a Save that failed between them) is still to save
  const saved = p.renders.filter((r) => r.saved && !r.to_save).length;
  const toSave = p.renders.filter((r) => r.to_save).length;
  // the Shopify draft isn't finished (a Save that failed in Shopify), images saved since aren't on it, or it was
  // deleted in Shopify, and Save makes it again
  const shopifyTodo = !!p.shopify?.pending;
  const draftGone = !!p.shopify?.gone;
  const textProblems = cleared ? [] : (p.shopify?.text_problems ?? []);
  const draftUrl = p.shopify?.url ?? null;
  // a change in review clears p.error, but the draft is still unfinished, so why stays until Save finishes it
  const shopifyError =
    shopifyTodo && !draftGone && p.status !== "saving" && p.shopify?.error
      ? `The Shopify draft isn’t finished: ${p.shopify.error}. Save again to finish it.`
      : null;
  const message = error ?? p.error ?? shopifyError;
  const driveReady = drive.connected && !!drive.folder_id;
  const saveBlocker = !driveReady
    ? "Set up Drive in Settings first"
    : busy
      ? "Wait until every slot has rendered"
      : toSave === 0 && !shopifyTodo
        ? saved
          ? "Approve another image to save it"
          : "Approve at least one image first"
        : null;
  const subject = [p.design.subject, ...(p.design.style ?? [])].filter(Boolean).join(", ");
  const meta = [
    p.kind === "pattern" ? `Pattern, ${inCm(p.repeat_in ?? 28)} repeat` : "Mural",
    `${p.design_size[0]} × ${p.design_size[1]} px`,
  ].join(" · ");
  // the rooms the picker chose from, said where it explains something: on a "Next best" chip
  const pool = p.design.folder
    ? `${p.design.rooms} approved ${p.kind} room${p.design.rooms === 1 ? "" : "s"}`
    : undefined;
  const toolRender = tool && p.renders.find((r) => r.id === tool.id);
  const onWaitFull = (r: RenderView) => setWaitingFull((w) => [...w, `${r.id}:${r.version}`]);

  return (
    <main className="mx-auto flex w-full max-w-7xl flex-col gap-8 px-6 pt-8 pb-32">
      <AutoRefresh active={live} seconds={2} />
      <DraftWatch productId={p.id} active={!!draftUrl && !shopifyTodo && !cleared && !live} />
      <header className="flex flex-col gap-5">
        <Breadcrumbs>
          <Breadcrumbs.Item href="/products">Products</Breadcrumbs.Item>
          <Breadcrumbs.Item>{p.sku}</Breadcrumbs.Item>
        </Breadcrumbs>
        <div className="flex items-start gap-4">
          <DesignThumb product={p} name={`${p.sku} – ${p.name}`} subject={subject} />
          <div className="flex min-w-0 flex-1 flex-col gap-1">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              {/* a long unbroken SKU breaks where it must instead of running off a phone's screen */}
              <h1 className="min-w-0 text-2xl font-semibold tracking-tight wrap-anywhere">{p.sku}</h1>
              <Chip variant="soft" color={productColor(p)}>
                {productLabel(p)}
              </Chip>
              {renamable && (
                <Tooltip delay={300}>
                  <Button
                    isIconOnly
                    size="sm"
                    variant="ghost"
                    aria-label="Edit SKU and name"
                    onPress={() => setRenaming(true)}
                  >
                    <Pencil />
                  </Button>
                  <Tooltip.Content>Edit SKU and name</Tooltip.Content>
                </Tooltip>
              )}
            </div>
            <OneLine text={p.name} className="text-sm" />
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-sm text-muted">
              <span className="tabular-nums">{meta}</span>
              {p.resolution.level && p.resolution.warning && (
                <Hover tip={p.resolution.warning} label="Resolution">
                  <Chip size="sm" variant="soft" color="warning">
                    <TriangleExclamation width={12} />
                    <Chip.Label>{RESOLUTION_LABEL[p.resolution.level]}</Chip.Label>
                  </Chip>
                </Hover>
              )}
            </div>
          </div>
        </div>
        {message && (
          <Alert status="danger" className="bg-surface-secondary">
            <Alert.Indicator />
            <Alert.Content>
              <Alert.Description>{message}</Alert.Description>
            </Alert.Content>
            {p.status === "failed" && !cleared && (
              <Button size="sm" isPending={pending} onPress={() => run(() => retryPicking(tab, p.id))}>
                Try again
              </Button>
            )}
          </Alert>
        )}
        {textProblems.length > 0 && (
          <Alert status="warning" className="bg-surface-secondary">
            <Alert.Indicator />
            <Alert.Content>
              <Alert.Title>Check the Shopify draft’s text before you publish it</Alert.Title>
              <Alert.Description>
                <ul className="list-disc pl-4">
                  {textProblems.map((x) => (
                    <li key={x}>{x}</li>
                  ))}
                </ul>
              </Alert.Description>
            </Alert.Content>
            {draftUrl && (
              <Button size="sm" variant="secondary" onPress={() => window.open(draftUrl, "_blank", "noopener")}>
                Draft in Shopify
              </Button>
            )}
          </Alert>
        )}
      </header>

      {cleared ? (
        <Cleared p={p} />
      ) : (
        <section className="flex flex-col gap-4">
          {(p.status === "selecting" || p.status === "rendering") && (
            <Working
              text={
                p.status === "selecting"
                  ? "Reading the design and picking 10 rooms"
                  : `Hanging the wallpaper: ${rendered} of ${rooms} rooms done`
              }
              since={p.created_at}
            />
          )}
          <div className="grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-3">
            {p.status === "selecting"
              ? Array.from({ length: SLOTS }, (_, i) => <PlaceholderCard key={i} index={i} />)
              : p.renders.map((r, i) => (
                  <SlotCard
                    key={r.id}
                    product={p}
                    kind={p.kind}
                    r={r}
                    index={i}
                    editable={editable}
                    saving={p.status === "saving"}
                    pool={pool}
                    waitingFull={waitsFull(r)}
                    onWaitFull={onWaitFull}
                    onView={(open) => setViewing({ id: r.id, open })}
                    onTool={(name) => setTool({ id: r.id, name })}
                  />
                ))}
            {p.guides &&
              p.renders.length > 0 &&
              GUIDES.filter((g) => p.guides?.[g.platform] !== undefined).map((g) => (
                <GuideCard
                  key={g.platform}
                  product={p}
                  platform={g.platform}
                  // with the name the workspace sells under there (Settings › Shops)
                  shop={[g.label, p.shops[g.platform]].filter(Boolean).join(" · ")}
                  saved={p.guides?.[g.platform] ?? false}
                />
              ))}
          </div>
        </section>
      )}

      {viewing !== null && (
        <Viewer
          product={p}
          kind={p.kind}
          renders={p.renders}
          id={viewing.id}
          editable={editable}
          initial={viewing.open}
          pool={pool}
          waitsFull={waitsFull}
          onShow={(id) => setViewing({ id })}
          onClose={() => setViewing(null)}
          onWaitFull={onWaitFull}
        />
      )}
      {tool && toolRender && (
        <ToolDialog
          key={`${tool.id}-${tool.name}`}
          product={p}
          r={toolRender}
          tool={tool.name}
          onClose={() => setTool(null)}
        />
      )}
      {renaming && <RenameDialog productId={p.id} sku={p.sku} name={p.name} onClose={() => setRenaming(false)} />}

      <ActionBar
        aria-label="Save"
        isOpen={viewing === null && (editable || p.status === "saving")}
      >
        {p.status === "saving" ? (
          <ActionBar.Prefix>
            <Working
              text={
                toSave
                  ? `Saving ${toSave} to “${drive.folder_name ?? "Drive"}”${p.shopify ? ", then Shopify" : ""}`
                  : "Finishing the Shopify draft"
              }
            />
          </ActionBar.Prefix>
        ) : p.status === "saved" && toApprove === 0 && toSave === 0 && !shopifyTodo ? (
          <>
            <ActionBar.Prefix>
              <span className="px-2 text-sm">Saved to “{p.drive_folder}”</span>
            </ActionBar.Prefix>
            <ActionBar.Content>
              {draftUrl && (
                <Button size="sm" variant="secondary" onPress={() => window.open(draftUrl, "_blank", "noopener")}>
                  Draft in Shopify
                </Button>
              )}
              <Button size="sm" onPress={() => p.drive_url && window.open(p.drive_url, "_blank", "noopener")}>
                Open in Drive
              </Button>
            </ActionBar.Content>
          </>
        ) : (
          <>
            <ActionBar.Prefix>
              <span className="px-2 text-sm text-muted tabular-nums">
                {saveBlocker ??
                  (toSave === 0
                    ? draftGone
                      ? "Draft deleted in Shopify"
                      : "The Shopify draft isn’t finished"
                    : saved
                      ? `${saved} saved, ${toSave} to save`
                      : `${approved} of ${rooms} approved`)}
              </span>
            </ActionBar.Prefix>
            <Separator />
            <ActionBar.Content>
              {p.drive_url && (
                <Button
                  size="sm"
                  variant="ghost"
                  aria-label="Open in Drive"
                  onPress={() => p.drive_url && window.open(p.drive_url, "_blank", "noopener")}
                >
                  {/* an icon on phones, where the bar is full */}
                  <ArrowUpRightFromSquare className="sm:hidden" />
                  <span className="hidden sm:inline">Open in Drive</span>
                </Button>
              )}
              {draftUrl && (
                <Button
                  size="sm"
                  variant="ghost"
                  aria-label="Draft in Shopify"
                  className="max-sm:hidden"
                  onPress={() => window.open(draftUrl, "_blank", "noopener")}
                >
                  Draft in Shopify
                </Button>
              )}
              <Button
                size="sm"
                variant="secondary"
                isDisabled={toApprove === 0}
                isPending={pending}
                onPress={() => run(() => approveAll(tab, p.id))}
              >
                Approve all{toApprove ? <span className="hidden sm:inline">&nbsp;({toApprove})</span> : null}
              </Button>
              <Button
                size="sm"
                isDisabled={(p.status !== "review" && p.status !== "saved") || saveBlocker !== null}
                isPending={pending}
                onPress={() => run(() => saveToDrive(tab, p.id))}
              >
                {toSave === 0 && draftGone ? (
                  "Make it again"
                ) : (
                  <>
                    {/* on phones the counts give way, so the note beside them stays readable */}
                    Save
                    <span className="hidden sm:inline">
                      &nbsp;
                      {toSave === 0 && shopifyTodo ? "to Shopify" : `${toSave || ""} ${saved ? "more" : "to Drive"}`}
                    </span>
                  </>
                )}
              </Button>
            </ActionBar.Content>
          </>
        )}
      </ActionBar>
    </main>
  );
}

// A finished draft can be deleted in Shopify, which the app only learns by asking: as the page opens, and when its tab
// is shown again (Draft in Shopify opens another).
function DraftWatch({ productId, active }: { productId: number; active: boolean }) {
  const router = useRouter();
  const tab = useTab();
  useEffect(() => {
    if (!active) return;
    const look = async () => {
      if (document.hidden) return;
      const res = await fetch(`/api/products/${productId}/draft?w=${encodeURIComponent(tab)}`, { method: "POST" }).catch(() => null);
      const body = res?.ok ? await res.json().catch(() => null) : null;
      if (body?.changed) router.refresh();
    };
    look();
    document.addEventListener("visibilitychange", look);
    return () => document.removeEventListener("visibilitychange", look);
  }, [productId, active, router, tab]);
  return null;
}

// A product cleared after 30 days (api/cleanup.py): what happened, its Drive folder, and its slots as a list.
function Cleared({ p }: { p: ProductDetail }) {
  const date = new Date(p.cleared_at ?? "").toLocaleDateString("en-GB", {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: TIME_ZONE,
  });
  return (
    <section className="flex flex-col gap-4">
      <Alert status="default" className="bg-surface-secondary">
        <Alert.Indicator />
        <Alert.Content>
          <Alert.Title>Images cleared on {date}</Alert.Title>
          <Alert.Description>
            {p.drive_url
              ? "The images and the design file were cleared from the app 30 days after this product was last saved or changed. The saved files are in Drive, untouched."
              : "The images and the design file were cleared from the app 30 days after this product was last changed. Nothing was saved to Drive: to make it again, start a new product with the design file."}
          </Alert.Description>
        </Alert.Content>
        {p.shopify?.url && (
          <Button size="sm" variant="secondary" onPress={() => window.open(p.shopify?.url ?? "", "_blank", "noopener")}>
            Draft in Shopify
          </Button>
        )}
        {p.drive_url && (
          <Button size="sm" onPress={() => p.drive_url && window.open(p.drive_url, "_blank", "noopener")}>
            Open in Drive
          </Button>
        )}
      </Alert>
      <Card className="p-0">
        <ul className="divide-y divide-separator">
          {p.renders
            .filter((r) => r.status !== "empty")
            .map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-5 py-3 text-sm">
                <span className="min-w-0">
                  <span className="font-medium">
                    {r.slot} · {r.label}
                  </span>
                  <span className="text-muted">
                    {" "}
                    · {roomLabel(r.room_type)}
                    {r.mockup_id ? ` #${r.mockup_id}` : ""}
                    {r.crop ? " · close-up" : ""}
                  </span>
                </span>
                {r.saved || r.decision !== "pending" ? (
                  <DecisionChip r={r} />
                ) : (
                  <span className="text-muted">Not approved</span>
                )}
              </li>
            ))}
        </ul>
      </Card>
    </section>
  );
}

// What the app is doing, with the dots loader and shimmering text; the time so far when `since` is given.
function Working({ text, since }: { text: string; since?: string | null }) {
  return (
    <div className="flex items-center gap-3 px-2 text-sm">
      <Loader variant="dots" size="sm" color="current">
        <Loader.Indicator />
        <Loader.Label>
          <TextShimmer>{text}</TextShimmer>
        </Loader.Label>
      </Loader>
      {since && <Elapsed since={since} />}
    </div>
  );
}

function Elapsed({ since }: { since: string }) {
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);
  if (now === null) return null;
  const s = Math.max(0, Math.round((now - new Date(since).getTime()) / 1000));
  return (
    <span className="text-muted tabular-nums">
      {Math.floor(s / 60)}:{String(s % 60).padStart(2, "0")}
    </span>
  );
}

function DesignThumb({ product, name, subject }: { product: Tagged; name: string; subject: string }) {
  const [open, setOpen] = useState(false);
  const src = previewUrl(product, "design.jpg");
  return (
    <>
      <Tooltip>
        <Button
          isIconOnly
          variant="ghost"
          aria-label="View the design"
          className="size-16 shrink-0 overflow-hidden rounded-2xl bg-surface-secondary p-0"
          onPress={() => setOpen(true)}
        >
          {/* eslint-disable-next-line @next/next/no-img-element -- the design at most 1024 px, through our proxy */}
          <img src={src} alt="" className="size-full object-cover" />
        </Button>
        <Tooltip.Content>View the design</Tooltip.Content>
      </Tooltip>
      <Modal.Backdrop isOpen={open} onOpenChange={setOpen}>
        <Modal.Container size="lg">
          <Modal.Dialog>
            <Modal.CloseTrigger />
            <Modal.Header>
              <Modal.Heading className="wrap-anywhere">{name}</Modal.Heading>
            </Modal.Header>
            <Modal.Body className="flex flex-col gap-3">
              {/* eslint-disable-next-line @next/next/no-img-element -- the design at most 1024 px */}
              <img src={src} alt={`The design: ${name}`} className="max-h-[70vh] w-full rounded-xl object-contain" />
              {subject && <p className="text-sm text-muted">As the AI read it: {subject}</p>}
            </Modal.Body>
          </Modal.Dialog>
        </Modal.Container>
      </Modal.Backdrop>
    </>
  );
}

// A shop's "How to measure your wall" image: made from a template with this design, so there's nothing to review.
function GuideCard({
  product,
  platform,
  shop,
  saved,
}: {
  product: Tagged & { guides_at: number };
  platform: "etsy" | "shopify";
  shop: string;
  saved: boolean;
}) {
  const [open, setOpen] = useState(false);
  const src = `${previewUrl(product, `guide-${platform}.jpg`)}&v=${product.guides_at}`;
  const alt = `How to measure your wall, ${shop}`;
  return (
    <Card className="gap-0 overflow-hidden p-0">
      <button
        type="button"
        aria-label={`View: ${alt}`}
        className="relative aspect-[4/3] cursor-[var(--cursor-interactive)] -outline-offset-2"
        onClick={() => setOpen(true)}
      >
        {/* eslint-disable-next-line @next/next/no-img-element -- made at 1200 px, through our proxy */}
        <img src={src} alt="" className="absolute inset-0 size-full object-contain" />
      </button>
      <div className="flex flex-1 flex-col gap-3 p-4">
        <div className="flex min-w-0 flex-col gap-0.5">
          <span className="truncate text-sm font-medium">11 · How to measure your wall</span>
          <span className="truncate text-xs text-muted">{shop}</span>
        </div>
        <div className="mt-auto flex min-h-8 items-center pt-1">
          {saved ? (
            <Chip size="sm" variant="soft" color="success">
              Saved
            </Chip>
          ) : (
            <span className="text-xs text-muted">Added when you save</span>
          )}
        </div>
      </div>
      <Modal.Backdrop isOpen={open} onOpenChange={setOpen}>
        <Modal.Container size="lg">
          <Modal.Dialog className="sm:max-w-3xl">
            <Modal.CloseTrigger />
            <Modal.Header>
              <Modal.Heading>{shop}</Modal.Heading>
            </Modal.Header>
            <Modal.Body>
              {/* eslint-disable-next-line @next/next/no-img-element -- made at 1200 px, through our proxy */}
              <img src={src} alt={alt} className="max-h-[75vh] w-full rounded-xl object-contain" />
            </Modal.Body>
          </Modal.Dialog>
        </Modal.Container>
      </Modal.Backdrop>
    </Card>
  );
}

// A slot while the rooms are picked: the halftone wave and the card's shape.
function PlaceholderCard({ index }: { index: number }) {
  return (
    <Card className="gap-0 overflow-hidden p-0">
      <SlotMedia product={{ id: 0, tag: "" }} r={null} index={index} working />
      <div className="flex flex-col gap-3 p-4">
        <Skeleton className="h-4 w-2/5 rounded-lg" />
        <Skeleton className="h-3 w-3/5 rounded-lg" />
        <Skeleton className="mt-1 h-8 w-1/2 rounded-full" />
      </div>
    </Card>
  );
}

function SlotCard({
  product,
  kind,
  r,
  index,
  editable,
  saving,
  pool,
  waitingFull,
  onWaitFull,
  onView,
  onTool,
}: {
  product: Tagged;
  kind: "mural" | "pattern";
  r: RenderView;
  index: number;
  editable: boolean;
  saving: boolean; // Save is running: the controls wait, disabled, where they are
  pool?: string;
  waitingFull: boolean;
  onWaitFull: (r: RenderView) => void;
  onView: (open?: Frame | "swap") => void;
  onTool: (name: ToolName) => void;
}) {
  const { pending, error, run, tab } = useAction();
  const shown = r.status === "done" || r.status === "qa_failed";
  const busy = BUSY.has(r.status);
  const canEdit = editable && shown;
  const room = r.mockup_id ? `${roomLabel(r.room_type)} #${r.mockup_id}${r.crop ? " · close-up" : ""}` : "No room";

  return (
    <Card className="gap-0 overflow-hidden p-0">
      <SlotMedia
        product={product}
        r={r}
        index={index}
        working={busy}
        dim={r.decision === "rejected"}
        onOpen={r.preview ? () => onView() : undefined}
      >
        {(r.lead || r.gap || r.enlarged) && (
          <div className="absolute top-3 left-3 flex gap-1.5">
            <SlotChips r={r} chipClass="bg-background/75 backdrop-blur-md" pool={pool} />
          </div>
        )}
        {!r.preview && !busy && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-1 bg-surface-secondary/80 p-6 text-center text-sm text-muted backdrop-blur-sm">
            <span>{r.status === "empty" ? "No room left in this folder" : RENDER_LABEL[r.status]}</span>
            {r.error && <span className="line-clamp-3 text-xs text-danger">{r.error}</span>}
          </div>
        )}
      </SlotMedia>

      <div className="flex flex-1 flex-col gap-3 p-4">
        <div className="flex min-w-0 flex-col gap-0.5">
          <div className="flex items-center justify-between gap-2">
            <span className="truncate text-sm font-medium">
              {r.slot} · {r.label}
            </span>
            {!editable && !saving && r.decision !== "pending" && <DecisionChip r={r} />}
          </div>
          <div className="flex min-w-0 items-center gap-1 text-xs text-muted">
            <span className="truncate">{room}</span>
            {r.reason && (
              <Hover label="Why this room" tip={r.reason}>
                <CircleInfo className="size-3.5" />
              </Hover>
            )}
          </div>
        </div>
        {r.status === "qa_failed" && (
          <p className="text-xs text-danger">
            QA failed: {(r.qa.reasons ?? []).map((x) => QA_LABEL[x] ?? x).join(", ")}. Swap the room or reject it.
          </p>
        )}
        {error && <p className="text-xs text-danger">{error}</p>}
        {(editable || saving) && r.status !== "empty" && (
          // one row in every state, so the cards keep their height while Save runs and as images are saved
          <div className="mt-auto flex min-h-8 flex-wrap items-center justify-between gap-2 pt-1">
            {r.saved ? (
              <DecisionChip r={r} />
            ) : (
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant={r.decision === "approved" ? "primary" : "secondary"}
                  isDisabled={saving || r.status !== "done"}
                  isPending={pending}
                  onPress={() => run(() => decide(tab, r.id, r.decision === "approved" ? "pending" : "approved"))}
                >
                  {r.decision === "approved" ? "Approved" : "Approve"}
                </Button>
                <Button
                  size="sm"
                  variant={r.decision === "rejected" ? "danger" : "danger-soft"}
                  isDisabled={saving || busy}
                  isPending={pending}
                  onPress={() => run(() => decide(tab, r.id, r.decision === "rejected" ? "pending" : "rejected"))}
                >
                  {r.decision === "rejected" ? "Rejected" : "Reject"}
                </Button>
              </div>
            )}
            <div className="flex">
              {!r.saved && (
                <>
                  <Tool
                    label="Swap room"
                    isDisabled={saving || !r.alternatives.length || busy}
                    onPress={() => onView("swap")}
                  >
                    <ArrowRightArrowLeft />
                  </Tool>
                  {kind === "mural" ? (
                    <Tool label="Move the mural" isDisabled={!canEdit} onPress={() => onTool("move")}>
                      <Hand />
                    </Tool>
                  ) : (
                    <Tool label="Pattern scale" isDisabled={!canEdit} onPress={() => onTool("scale")}>
                      <ArrowsExpandHorizontal />
                    </Tool>
                  )}
                </>
              )}
              <Tool
                label={r.saved ? "See the Etsy and Shopify frames" : "Reposition the Etsy and Shopify frames"}
                isDisabled={r.saved ? !shown : !canEdit}
                onPress={() => onView("etsy")}
              >
                <Crop />
              </Tool>
              <Tool
                label={r.full ? "Open full size" : r.full_failed ? "Full size failed: try again" : "Full size"}
                isDisabled={!shown || busy || (saving && !r.full)}
                isPending={waitingFull}
                onPress={() =>
                  r.full
                    ? window.open(previewUrl(product, r.full), "_blank", "noopener")
                    : run(() => requestFull(tab, r.id), () => onWaitFull(r))
                }
              >
                <ArrowUpRightFromSquare />
              </Tool>
            </div>
          </div>
        )}
      </div>
    </Card>
  );
}
