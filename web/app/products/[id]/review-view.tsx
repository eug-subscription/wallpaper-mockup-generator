"use client";
import {
  ArrowRightArrowLeft,
  ArrowsExpandHorizontal,
  ArrowUpRightFromSquare,
  CircleInfo,
  Crop,
  Hand,
  TriangleExclamation,
} from "@gravity-ui/icons";
import { ActionBar, Loader, TextShimmer } from "@heroui-pro/react";
import { Alert, Breadcrumbs, Button, Card, Chip, Modal, Separator, Skeleton, Tooltip } from "@heroui/react";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { AutoRefresh } from "@/lib/auto-refresh";
import { DECISION_COLOR, PRODUCT_COLOR, PRODUCT_LABEL, QA_LABEL, RENDER_LABEL, roomLabel } from "@/lib/product-display";
import { previewUrl, type DriveStatus, type ProductDetail, type RenderView } from "@/lib/types";
import { inCm } from "@/lib/units";
import { approveAll, decide, requestFull, saveToDrive } from "../actions";
import { SlotMedia } from "./slot-media";
import { BUSY, Tool, ToolDialog, type ToolName, useAction } from "./slot-tools";
import { Viewer } from "./viewer";

const SLOTS = 10;
const RESOLUTION_LABEL = { soft: "Low resolution", close_ups: "Soft close-ups" };

export function ReviewView({ product: p, drive }: { product: ProductDetail; drive: DriveStatus }) {
  const { pending, error, run } = useAction();
  const [waitingFull, setWaitingFull] = useState<number[]>([]);
  const [viewing, setViewing] = useState<number | null>(null); // the render open in the viewer
  const [tool, setTool] = useState<{ id: number; name: ToolName } | null>(null);
  const busy = p.renders.some((r) => BUSY.has(r.status));
  const waiting = waitingFull.some((id) => !p.renders.find((r) => r.id === id)?.full);
  const live = ["selecting", "rendering", "saving"].includes(p.status) || busy || waiting;
  const editable = p.status === "rendering" || p.status === "review";
  const rooms = p.renders.filter((r) => r.status !== "empty").length;
  const rendered = p.renders.filter((r) => r.status === "done" || r.status === "qa_failed").length;
  const approved = p.renders.filter((r) => r.decision === "approved").length;
  const toApprove = p.renders.filter((r) => r.status === "done" && r.decision === "pending").length;
  const driveReady = drive.connected && !!drive.folder_id;
  const saveBlocker = !driveReady
    ? "Set up Drive in Settings first"
    : busy
      ? "Wait until every slot has rendered"
      : approved === 0
        ? "Approve at least one image first"
        : null;
  const subject = [p.design.subject, ...(p.design.style ?? [])].filter(Boolean).join(", ");
  const meta = [
    p.kind === "pattern" ? `Pattern, ${inCm(p.repeat_in ?? 28)} repeat` : "Mural",
    `${p.design_size[0]} × ${p.design_size[1]} px`,
    p.design.folder ? `${p.design.rooms} approved rooms` : null,
  ]
    .filter(Boolean)
    .join(" · ");
  const toolRender = tool && p.renders.find((r) => r.id === tool.id);
  const onWaitFull = (id: number) => setWaitingFull((w) => [...w, id]);

  return (
    <main className="mx-auto flex w-full max-w-7xl flex-col gap-8 px-6 pt-8 pb-32">
      <AutoRefresh active={live} seconds={2} />
      <header className="flex flex-col gap-5">
        <Breadcrumbs>
          <Breadcrumbs.Item href="/products">Products</Breadcrumbs.Item>
          <Breadcrumbs.Item>{p.sku}</Breadcrumbs.Item>
        </Breadcrumbs>
        <div className="flex items-start gap-4">
          <DesignThumb productId={p.id} name={`${p.sku} – ${p.name}`} subject={subject} />
          <div className="flex min-w-0 flex-1 flex-col gap-1">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              {/* a long unbroken SKU breaks where it must instead of running off a phone's screen */}
              <h1 className="min-w-0 text-2xl font-semibold tracking-tight wrap-anywhere">{p.sku}</h1>
              <Chip variant="soft" color={PRODUCT_COLOR[p.status]}>
                {PRODUCT_LABEL[p.status]}
              </Chip>
            </div>
            <OneLine text={p.name} />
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
        {(error || p.error) && (
          <Alert status="danger" className="bg-surface-secondary">
            <Alert.Indicator />
            <Alert.Content>
              <Alert.Description>{error ?? p.error}</Alert.Description>
            </Alert.Content>
          </Alert>
        )}
      </header>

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
                  productId={p.id}
                  kind={p.kind}
                  r={r}
                  index={i}
                  editable={editable}
                  waitingFull={waitingFull.includes(r.id) && !r.full}
                  onWaitFull={onWaitFull}
                  onView={() => setViewing(r.id)}
                  onTool={(name) => setTool({ id: r.id, name })}
                />
              ))}
        </div>
      </section>

      {viewing !== null && (
        <Viewer
          productId={p.id}
          kind={p.kind}
          renders={p.renders}
          id={viewing}
          editable={editable}
          paused={tool !== null}
          waitingFull={waitingFull}
          onShow={setViewing}
          onClose={() => setViewing(null)}
          onTool={(id, name) => setTool({ id, name })}
          onWaitFull={onWaitFull}
        />
      )}
      {/* after the viewer, so a tool opened from it stacks on top */}
      {tool && toolRender && (
        <ToolDialog
          key={`${tool.id}-${tool.name}`}
          productId={p.id}
          r={toolRender}
          tool={tool.name}
          onClose={() => setTool(null)}
        />
      )}

      <ActionBar
        aria-label="Save"
        isOpen={viewing === null && (editable || p.status === "saving" || (p.status === "saved" && !!p.drive_url))}
      >
        {p.status === "saving" ? (
          <ActionBar.Prefix>
            <Working text={`Saving ${approved} to “${drive.folder_name ?? "Drive"}”`} />
          </ActionBar.Prefix>
        ) : p.status === "saved" ? (
          <>
            <ActionBar.Prefix>
              <span className="px-2 text-sm">Saved to “{p.drive_folder}”</span>
            </ActionBar.Prefix>
            <ActionBar.Content>
              <Button size="sm" onPress={() => p.drive_url && window.open(p.drive_url, "_blank", "noopener")}>
                Open in Drive
              </Button>
            </ActionBar.Content>
          </>
        ) : (
          <>
            <ActionBar.Prefix>
              <span className="px-2 text-sm text-muted tabular-nums">
                {saveBlocker ?? `${approved} of ${rooms} approved`}
              </span>
            </ActionBar.Prefix>
            <Separator />
            <ActionBar.Content>
              <Button
                size="sm"
                variant="secondary"
                isDisabled={toApprove === 0}
                isPending={pending}
                onPress={() => run(() => approveAll(p.id))}
              >
                Approve all{toApprove ? <span className="hidden sm:inline">&nbsp;({toApprove})</span> : null}
              </Button>
              <Button
                size="sm"
                isDisabled={p.status !== "review" || saveBlocker !== null}
                isPending={pending}
                onPress={() => run(() => saveToDrive(p.id))}
              >
                {/* on phones the counts give way, so the note beside them stays readable */}
                Save<span className="hidden sm:inline">&nbsp;{approved} to Drive</span>
              </Button>
            </ActionBar.Content>
          </>
        )}
      </ActionBar>
    </main>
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

// A tooltip on something that isn't a button (a chip, an icon), reachable by keyboard through Tooltip.Trigger.
function Hover({ tip, label, children }: { tip: ReactNode; label: string; children: ReactNode }) {
  return (
    <Tooltip delay={300}>
      <Tooltip.Trigger aria-label={label} className="inline-flex rounded-full">
        {children}
      </Tooltip.Trigger>
      {/* whole words: the tooltip's own wrapping breaks anywhere, which suits only short labels */}
      <Tooltip.Content className="max-w-xs break-normal">{tip}</Tooltip.Content>
    </Tooltip>
  );
}

// One line of text, with the whole of it on hover when it doesn't fit.
function OneLine({ text }: { text: string }) {
  const ref = useRef<HTMLParagraphElement>(null);
  const [clipped, setClipped] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setClipped(el.scrollWidth > el.clientWidth));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const line = (
    <p ref={ref} className="truncate text-sm">
      {text}
    </p>
  );
  if (!clipped) return line;
  return (
    <Tooltip delay={300}>
      <Tooltip.Trigger aria-label={text} className="min-w-0">
        {line}
      </Tooltip.Trigger>
      <Tooltip.Content className="max-w-md wrap-anywhere">{text}</Tooltip.Content>
    </Tooltip>
  );
}

function DesignThumb({ productId, name, subject }: { productId: number; name: string; subject: string }) {
  const [open, setOpen] = useState(false);
  const src = previewUrl(productId, "design.jpg");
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

// A slot while the rooms are picked: the halftone wave and the card's shape.
function PlaceholderCard({ index }: { index: number }) {
  return (
    <Card className="gap-0 overflow-hidden p-0">
      <SlotMedia productId={0} r={null} index={index} working />
      <div className="flex flex-col gap-3 p-4">
        <Skeleton className="h-4 w-2/5 rounded-lg" />
        <Skeleton className="h-3 w-3/5 rounded-lg" />
        <Skeleton className="mt-1 h-8 w-1/2 rounded-full" />
      </div>
    </Card>
  );
}

function SlotCard({
  productId,
  kind,
  r,
  index,
  editable,
  waitingFull,
  onWaitFull,
  onView,
  onTool,
}: {
  productId: number;
  kind: "mural" | "pattern";
  r: RenderView;
  index: number;
  editable: boolean;
  waitingFull: boolean;
  onWaitFull: (id: number) => void;
  onView: () => void;
  onTool: (name: ToolName) => void;
}) {
  const { pending, error, run } = useAction();
  const shown = r.status === "done" || r.status === "qa_failed";
  const busy = BUSY.has(r.status);
  const canEdit = editable && shown;
  const room = r.mockup_id ? `${roomLabel(r.room_type)} #${r.mockup_id}${r.crop ? " · close-up" : ""}` : "No room";

  return (
    <Card className="gap-0 overflow-hidden p-0">
      <SlotMedia
        productId={productId}
        r={r}
        index={index}
        working={busy}
        dim={r.decision === "rejected"}
        onOpen={r.preview ? onView : undefined}
      >
        {(r.lead || r.gap) && (
          <div className="absolute top-3 left-3 flex gap-1.5">
            {r.lead && (
              <Hover label="First photo" tip="The listing's first photo. Its Etsy crop is always 4:3.">
                <Chip size="sm" variant="soft" className="bg-background/75 backdrop-blur-md">
                  First photo
                </Chip>
              </Hover>
            )}
            {r.gap && (
              <Hover label="Gap" tip="No approved room fitted this slot well, so it holds the next best room.">
                <Chip size="sm" variant="soft" color="warning" className="bg-background/75 backdrop-blur-md">
                  Gap
                </Chip>
              </Hover>
            )}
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
            {!editable && r.decision !== "pending" && (
              <Chip size="sm" variant="soft" color={DECISION_COLOR[r.decision]}>
                {r.decision === "approved" ? "Approved" : "Rejected"}
              </Chip>
            )}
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
        {editable && r.status !== "empty" && (
          <div className="mt-auto flex flex-wrap items-center justify-between gap-2 pt-1">
            <div className="flex gap-2">
              <Button
                size="sm"
                variant={r.decision === "approved" ? "primary" : "secondary"}
                isDisabled={r.status !== "done"}
                isPending={pending}
                onPress={() => run(() => decide(r.id, r.decision === "approved" ? "pending" : "approved"))}
              >
                {r.decision === "approved" ? "Approved" : "Approve"}
              </Button>
              <Button
                size="sm"
                variant={r.decision === "rejected" ? "danger" : "danger-soft"}
                isDisabled={busy}
                isPending={pending}
                onPress={() => run(() => decide(r.id, r.decision === "rejected" ? "pending" : "rejected"))}
              >
                {r.decision === "rejected" ? "Rejected" : "Reject"}
              </Button>
            </div>
            <div className="flex">
              <Tool label="Swap room" isDisabled={!r.alternatives.length || busy} onPress={() => onTool("swap")}>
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
              <Tool label="Crops" isDisabled={!canEdit} onPress={() => onTool("crops")}>
                <Crop />
              </Tool>
              <Tool
                label={r.full ? "Open full size" : "Full size"}
                isDisabled={!shown || busy}
                isPending={waitingFull}
                onPress={() =>
                  r.full
                    ? window.open(previewUrl(productId, r.full), "_blank", "noopener")
                    : run(() => requestFull(r.id), () => onWaitFull(r.id))
                }
              >
                <ArrowUpRightFromSquare />
              </Tool>
            </div>
          </div>
        )}
        {!editable && r.exports.etsy && (
          <p className="text-xs text-muted tabular-nums">
            {r.exports.etsy.name} · Etsy {r.exports.etsy.width} × {r.exports.etsy.height},{" "}
            {(r.exports.etsy.bytes / 2 ** 20).toFixed(1)} MB · Shopify 2048 × 2048
          </p>
        )}
      </div>
    </Card>
  );
}
