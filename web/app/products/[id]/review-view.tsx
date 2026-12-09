"use client";
import {
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowRightArrowLeft,
  ArrowsExpandHorizontal,
  ArrowUp,
  ArrowUpRightFromSquare,
  Crop,
  Hand,
  TriangleExclamation,
} from "@gravity-ui/icons";
import { ActionBar, Loader, Segment, TextShimmer } from "@heroui-pro/react";
import {
  Alert,
  Breadcrumbs,
  Button,
  Card,
  Chip,
  Label,
  Modal,
  NumberField,
  Separator,
  Skeleton,
  Tooltip,
} from "@heroui/react";
import { useRouter } from "next/navigation";
import { type ComponentProps, useEffect, useRef, useState, useTransition } from "react";
import { AutoRefresh } from "@/lib/auto-refresh";
import {
  DECISION_COLOR,
  PRODUCT_COLOR,
  PRODUCT_LABEL,
  QA_LABEL,
  RENDER_LABEL,
  roomLabel,
} from "@/lib/product-display";
import {
  previewUrl,
  type ActionResult,
  type Box,
  type DriveStatus,
  type EtsyShape,
  type ProductDetail,
  type RenderView,
} from "@/lib/types";
import { inCm } from "@/lib/units";
import {
  approveAll,
  decide,
  moveCrop,
  moveMural,
  requestFull,
  saveToDrive,
  setEtsyShape,
  setRepeat,
  swap,
} from "../actions";
import { SlotMedia } from "./slot-media";

type Dialog = "swap" | "move" | "scale" | "crops" | null;
type Run = (fn: () => Promise<ActionResult>, then?: () => void) => void;

function useAction() {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const run: Run = (fn, then) =>
    start(async () => {
      const r = await fn();
      setError(r.ok ? null : r.error);
      if (r.ok) then?.();
      router.refresh();
    });
  return { pending, error, run };
}

const BUSY = new Set(["queued", "rendering"]);
const SLOTS = 10;

export function ReviewView({ product: p, drive }: { product: ProductDetail; drive: DriveStatus }) {
  const { pending, error, run } = useAction();
  const [waitingFull, setWaitingFull] = useState<number[]>([]);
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
    ? "Connect Drive and pick the output folder in Settings first"
    : busy
      ? "Wait until every slot has rendered"
      : approved === 0
        ? "Approve at least one image first"
        : null;
  const subject = [p.design.subject, ...(p.design.style ?? [])].filter(Boolean).join(", ");

  return (
    <main className="mx-auto flex w-full max-w-7xl flex-col gap-8 px-6 pt-8 pb-32">
      <AutoRefresh active={live} seconds={2} />
      <header className="flex flex-col gap-5">
        <Breadcrumbs>
          <Breadcrumbs.Item href="/products">Products</Breadcrumbs.Item>
          <Breadcrumbs.Item>{p.sku}</Breadcrumbs.Item>
        </Breadcrumbs>
        <div className="flex items-start gap-5">
          <DesignThumb productId={p.id} name={`${p.sku} – ${p.name}`} />
          <div className="flex min-w-0 flex-col gap-1.5">
            <div className="flex flex-wrap items-center gap-3">
              {/* a long unbroken name (a pasted URL) breaks where it must instead of running off a phone's screen */}
              <h1 className="min-w-0 text-2xl font-semibold tracking-tight wrap-anywhere">
                {p.sku} – {p.name}
              </h1>
              <Chip variant="soft" color={PRODUCT_COLOR[p.status]}>
                {PRODUCT_LABEL[p.status]}
              </Chip>
            </div>
            <p className="text-sm text-muted">
              {p.kind === "pattern" ? `Pattern, ${inCm(p.repeat_in ?? 28)} repeat` : "Mural, covering each wall"} ·{" "}
              <span className="tabular-nums">
                {p.design_size[0]} × {p.design_size[1]} px
              </span>
              {p.design.folder ? ` · rooms from “${p.design.folder}” (${p.design.rooms} approved)` : ""}
            </p>
            {subject && <p className="text-sm text-muted">The design, as the AI read it: {subject}</p>}
            {p.resolution.warning && (
              <p className="flex items-start gap-1.5 text-sm text-warning">
                <TriangleExclamation className="mt-0.5 size-4 shrink-0" />
                {p.resolution.warning}
              </p>
            )}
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
        {p.gaps.length > 0 && (
          <p className="text-sm text-muted">
            No approved room fitted {p.gaps.length === 1 ? "slot" : "slots"} {p.gaps.map((g) => g.slot).join(", ")}{" "}
            well, so {p.gaps.length === 1 ? "it holds" : "they hold"} the next best room (marked Gap)
            {p.gaps.some((g) => g.empty) ? "; slots marked “No room” had none left" : ""}.
          </p>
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
                  onWaitFull={(id) => setWaitingFull((w) => [...w, id])}
                />
              ))}
        </div>
      </section>

      <ActionBar aria-label="Save" isOpen={editable || p.status === "saving" || (p.status === "saved" && !!p.drive_url)}>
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
                Approve all{toApprove ? ` (${toApprove})` : ""}
              </Button>
              <Button
                size="sm"
                isDisabled={p.status !== "review" || saveBlocker !== null}
                isPending={pending}
                onPress={() => run(() => saveToDrive(p.id))}
              >
                Save {approved} to Drive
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

function DesignThumb({ productId, name }: { productId: number; name: string }) {
  const [open, setOpen] = useState(false);
  const src = previewUrl(productId, "design.jpg");
  return (
    <>
      <Tooltip>
        <Button
          isIconOnly
          variant="ghost"
          aria-label="View the design"
          className="size-20 shrink-0 overflow-hidden rounded-2xl bg-surface-secondary p-0"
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
              <Modal.Heading>{name}</Modal.Heading>
            </Modal.Header>
            <Modal.Body>
              {/* eslint-disable-next-line @next/next/no-img-element -- the design at most 1024 px */}
              <img src={src} alt={`The design: ${name}`} className="max-h-[70vh] w-full rounded-xl object-contain" />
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
        <Skeleton className="h-3 w-4/5 rounded-lg" />
        <Skeleton className="mt-1 h-8 w-1/2 rounded-full" />
      </div>
    </Card>
  );
}

// An icon-only tool on a slot card, named by its tooltip.
function Tool({ label, ...props }: { label: string } & ComponentProps<typeof Button>) {
  return (
    <Tooltip>
      <Button isIconOnly size="sm" variant="ghost" aria-label={label} {...props} />
      <Tooltip.Content>{label}</Tooltip.Content>
    </Tooltip>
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
}: {
  productId: number;
  kind: "mural" | "pattern";
  r: RenderView;
  index: number;
  editable: boolean;
  waitingFull: boolean;
  onWaitFull: (id: number) => void;
}) {
  const { pending, error, run } = useAction();
  const [dialog, setDialog] = useState<Dialog>(null);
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
        onOpen={canEdit ? () => setDialog("crops") : undefined}
      >
        {(r.lead || r.gap) && (
          <div className="pointer-events-none absolute top-3 left-3 flex gap-1.5">
            {r.lead && (
              <Chip size="sm" variant="soft" className="bg-background/75 backdrop-blur-md">
                First photo
              </Chip>
            )}
            {r.gap && (
              <Chip size="sm" variant="soft" color="warning" className="bg-background/75 backdrop-blur-md">
                Gap
              </Chip>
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
          <span className="truncate text-xs text-muted">{room}</span>
        </div>
        {r.reason && <p className="line-clamp-2 text-xs text-muted">{r.reason}</p>}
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
              <Tool label="Swap room" isDisabled={!r.alternatives.length || busy} onPress={() => setDialog("swap")}>
                <ArrowRightArrowLeft />
              </Tool>
              {kind === "mural" ? (
                <Tool label="Move the mural" isDisabled={!canEdit} onPress={() => setDialog("move")}>
                  <Hand />
                </Tool>
              ) : (
                <Tool label="Pattern scale" isDisabled={!canEdit} onPress={() => setDialog("scale")}>
                  <ArrowsExpandHorizontal />
                </Tool>
              )}
              <Tool label="Crops" isDisabled={!canEdit} onPress={() => setDialog("crops")}>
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

      <Modal.Backdrop isOpen={dialog !== null} onOpenChange={(open) => !open && setDialog(null)}>
        <Modal.Container size={dialog === "crops" || dialog === "move" ? "lg" : "md"}>
          <Modal.Dialog className={dialog === "crops" ? "sm:max-w-5xl" : undefined}>
            <Modal.CloseTrigger />
            <Modal.Header>
              <Modal.Heading>
                {dialog === "swap" && `Swap slot ${r.slot}: ${r.label}`}
                {dialog === "move" && `Move the mural: slot ${r.slot}`}
                {dialog === "scale" && `Pattern scale: slot ${r.slot}`}
                {dialog === "crops" && `Crops: slot ${r.slot}`}
              </Modal.Heading>
            </Modal.Header>
            <Modal.Body>
              {dialog === "swap" && (
                <SwapList
                  r={r}
                  pending={pending}
                  onPick={(id) => run(() => swap(r.id, id), () => setDialog(null))}
                />
              )}
              {dialog === "move" && <MovePanel productId={productId} r={r} pending={pending} run={run} />}
              {dialog === "scale" && (
                <ScalePanel r={r} pending={pending} onApply={(v) => run(() => setRepeat(r.id, v), () => setDialog(null))} />
              )}
              {dialog === "crops" && <CropsPanel productId={productId} r={r} pending={pending} run={run} />}
              {error && <p className="text-sm text-danger">{error}</p>}
            </Modal.Body>
          </Modal.Dialog>
        </Modal.Container>
      </Modal.Backdrop>
    </Card>
  );
}

function SwapList({ r, pending, onPick }: { r: RenderView; pending: boolean; onPick: (id: number) => void }) {
  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-muted">
        The next {r.alternatives.length} rooms for this slot, best first{r.crop ? ", shown as a close-up" : ""}. The new
        room renders in a few seconds.
      </p>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {r.alternatives.map((a) => (
          <button
            key={a.mockup_id}
            type="button"
            disabled={pending}
            onClick={() => onPick(a.mockup_id)}
            className="flex cursor-[var(--cursor-interactive)] flex-col gap-1 overflow-hidden rounded-2xl bg-surface-secondary text-left outline-none hover:ring-2 hover:ring-accent/40 focus-visible:ring-2 focus-visible:ring-focus disabled:opacity-50"
          >
            {/* eslint-disable-next-line @next/next/no-img-element -- the room photo through our proxy */}
            <img src={`/files/${a.mockup_id}/${a.thumb}`} alt="" className="aspect-[4/3] w-full object-cover" />
            <span className="px-3 pt-1 text-sm font-medium">
              {roomLabel(a.room_type)} #{a.mockup_id}
            </span>
            <span className="line-clamp-2 px-3 pb-3 text-xs text-muted">{a.summary}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

function MovePanel({ productId, r, pending, run }: { productId: number; r: RenderView; pending: boolean; run: Run }) {
  const [step, setStep] = useState(6);
  const [x, y] = r.offset ?? [0, 0];
  const busy = BUSY.has(r.status);
  const moves = [
    { label: "Left", Icon: ArrowLeft, dx: -step, dy: 0 },
    { label: "Right", Icon: ArrowRight, dx: step, dy: 0 },
    { label: "Up", Icon: ArrowUp, dx: 0, dy: -step },
    { label: "Down", Icon: ArrowDown, dx: 0, dy: step },
  ];
  return (
    <div className="flex flex-col gap-4">
      <div className="relative overflow-hidden rounded-xl bg-surface-secondary">
        {r.preview && (
          // eslint-disable-next-line @next/next/no-img-element -- served by our own proxy
          <img src={previewUrl(productId, r.preview)} alt="" className="max-h-[55vh] w-full object-contain" />
        )}
        {busy && <div className="halftone" />}
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-1">
          {moves.map(({ label, Icon, dx, dy }) => (
            <Tool
              key={label}
              label={`${label} ${step} in`}
              variant="secondary"
              isDisabled={busy || pending}
              onPress={() => run(() => moveMural(r.id, [x + dx, y + dy]))}
            >
              <Icon />
            </Tool>
          ))}
        </div>
        <Segment aria-label="Step" size="sm" selectedKey={String(step)} onSelectionChange={(k) => setStep(Number(k))}>
          {[1, 6, 24].map((s) => (
            <Segment.Item key={s} id={String(s)}>
              {s} in
            </Segment.Item>
          ))}
        </Segment>
      </div>
      <p className="text-sm text-muted">
        The mural always covers the wall, so it moves only as far as its spare artwork allows. Offset from the
        wallpaper area&apos;s top-left: {inCm(x)} across, {inCm(y)} down
        {r.mural_in ? `; mural ${inCm(r.mural_in[0], 0)} × ${inCm(r.mural_in[1], 0)}` : ""}. Moving it sets the
        decision back to pending.
      </p>
    </div>
  );
}

function ScalePanel({ r, pending, onApply }: { r: RenderView; pending: boolean; onApply: (v: number) => void }) {
  const current = r.repeat_in ?? 28;
  const [value, setValue] = useState(current);
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end gap-3">
        <NumberField
          variant="secondary"
          minValue={2}
          maxValue={200}
          step={0.5}
          value={value}
          onChange={(v) => setValue(v ?? current)}
        >
          <Label>Repeat width (in)</Label>
          <NumberField.Group className="max-w-40">
            <NumberField.DecrementButton />
            <NumberField.Input />
            <NumberField.IncrementButton />
          </NumberField.Group>
        </NumberField>
        <Button variant="secondary" onPress={() => setValue(Math.round(value * 0.9 * 100) / 100)}>
          −10%
        </Button>
        <Button variant="secondary" onPress={() => setValue(Math.round(value * 1.1 * 100) / 100)}>
          +10%
        </Button>
      </div>
      <p className="text-sm text-muted">
        Now {inCm(current)}; new {inCm(value)}. This image only; it re-renders and goes back to pending.
      </p>
      <div>
        <Button isDisabled={value === current} isPending={pending} onPress={() => onApply(value)}>
          Apply
        </Button>
      </div>
    </div>
  );
}

const SHAPES: { id: EtsyShape; label: string }[] = [
  { id: "landscape", label: "4:3" },
  { id: "portrait", label: "3:4" },
  { id: "square", label: "Square" },
];

function CropsPanel({ productId, r, pending, run }: { productId: number; r: RenderView; pending: boolean; run: Run }) {
  if (!r.preview || !r.crops.etsy || !r.crops.shopify) return <p className="text-sm text-muted">Not rendered yet.</p>;
  const busy = BUSY.has(r.status) || pending;
  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-muted">
        Drag a box to reposition it. Each export is rendered at full size from the design file when you save.
      </p>
      <div className="grid gap-6 md:grid-cols-2">
        <div className="flex flex-col gap-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm font-medium">Etsy</span>
            <Segment
              aria-label="Etsy shape"
              size="sm"
              isDisabled={r.lead || busy}
              selectedKey={r.etsy_shape ?? "landscape"}
              onSelectionChange={(k) => run(() => setEtsyShape(r.id, k as EtsyShape))}
            >
              {SHAPES.map((s) => (
                <Segment.Item key={s.id} id={s.id}>
                  {s.label}
                </Segment.Item>
              ))}
            </Segment>
          </div>
          <CropBox
            key={`${r.version}-${r.crops.etsy.join()}`}
            src={previewUrl(productId, r.preview)}
            frame={r.frame}
            box={r.crops.etsy}
            disabled={busy}
            onMove={(xy) => run(() => moveCrop(r.id, "etsy", xy))}
          />
          <p className="text-xs text-muted tabular-nums">
            {r.etsy_shape === "portrait" ? "2250 × 3000" : r.etsy_shape === "square" ? "2250 × 2250" : "3000 × 2250"} px
            {r.lead ? " · the listing's first photo is always 4:3" : ""}
          </p>
        </div>
        <div className="flex flex-col gap-2">
          <span className="flex h-7 items-center text-sm font-medium">Shopify</span>
          <CropBox
            key={`${r.version}-${r.crops.shopify.join()}`}
            src={previewUrl(productId, r.preview)}
            frame={r.frame}
            box={r.crops.shopify}
            disabled={busy}
            onMove={(xy) => run(() => moveCrop(r.id, "shopify", xy))}
          />
          <p className="text-xs text-muted tabular-nums">2048 × 2048 px</p>
        </div>
      </div>
    </div>
  );
}

// The preview with a crop box over it. Boxes are shares of the photo; the preview shows the slot's frame (the whole
// photo, or a close-up), so positions are converted between the two.
function CropBox({
  src,
  frame,
  box,
  disabled,
  onMove,
}: {
  src: string;
  frame: Box;
  box: Box;
  disabled: boolean;
  onMove: (xy: [number, number]) => void;
}) {
  const [fx, fy, fw, fh] = frame;
  const w = box[2] / fw;
  const h = box[3] / fh;
  const [pos, setPos] = useState<[number, number] | null>(null);
  const drag = useRef<{ px: number; py: number; left: number; top: number; width: number; height: number } | null>(
    null,
  );
  const left = pos ? pos[0] : (box[0] - fx) / fw;
  const top = pos ? pos[1] : (box[1] - fy) / fh;
  const clamp = (v: number, size: number) => Math.min(Math.max(v, 0), 1 - size);

  return (
    <div className="relative select-none overflow-hidden rounded-xl bg-surface-secondary">
      {/* eslint-disable-next-line @next/next/no-img-element -- served by our own proxy */}
      <img src={src} alt="" className="block w-full" draggable={false} />
      <div className="absolute inset-0 bg-black/45" style={{ clipPath: hole(left, top, w, h) }} />
      <div
        className={`absolute border-2 border-white shadow ${disabled ? "" : "cursor-move"}`}
        style={{ left: `${left * 100}%`, top: `${top * 100}%`, width: `${w * 100}%`, height: `${h * 100}%` }}
        onPointerDown={(e) => {
          if (disabled) return;
          const parent = (e.currentTarget.parentElement as HTMLElement).getBoundingClientRect();
          e.currentTarget.setPointerCapture(e.pointerId);
          drag.current = { px: e.clientX, py: e.clientY, left, top, width: parent.width, height: parent.height };
        }}
        onPointerMove={(e) => {
          const d = drag.current;
          if (!d) return;
          setPos([
            clamp(d.left + (e.clientX - d.px) / d.width, w),
            clamp(d.top + (e.clientY - d.py) / d.height, h),
          ]);
        }}
        onPointerUp={() => {
          const d = drag.current;
          drag.current = null;
          if (!d || !pos) return;
          onMove([fx + pos[0] * fw, fy + pos[1] * fh]); // stays where dropped until the saved crop arrives
        }}
      />
    </div>
  );
}

// A clip path covering everything but the crop box, so the parts left out are dimmed.
function hole(left: number, top: number, w: number, h: number): string {
  const p = (v: number) => `${(v * 100).toFixed(2)}%`;
  const [l, t, r, b] = [p(left), p(top), p(left + w), p(top + h)];
  return `polygon(0 0, 100% 0, 100% 100%, 0 100%, 0 0, ${l} ${t}, ${l} ${b}, ${r} ${b}, ${r} ${t}, ${l} ${t})`;
}
