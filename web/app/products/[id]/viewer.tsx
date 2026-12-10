"use client";
// The image viewer (HANDOVER §7.2): one slot's render on a dark screen, zoomed and panned, the slots in turn, its
// decision and tools. Zooming past the 1600 px preview loads the full-size render (the frame at the plate's
// resolution) and swaps it in. Keys: ← → slots, A approve, R reject, + − zoom, 0 fit, 1 100%, Esc close.
import {
  ArrowRightArrowLeft,
  ArrowsExpandHorizontal,
  ArrowUpRightFromSquare,
  ChevronLeft,
  ChevronRight,
  CircleInfo,
  Crop,
  Hand,
  Minus,
  Plus,
  Xmark,
} from "@gravity-ui/icons";
import { Segment } from "@heroui-pro/react";
import { Button, Chip, Kbd, Modal, Separator, Spinner, Tooltip } from "@heroui/react";
import { type ReactElement, type ReactNode, type RefObject, useEffect, useRef, useState } from "react";
import { DECISION_COLOR, QA_LABEL, roomLabel } from "@/lib/product-display";
import { previewUrl, type RenderView } from "@/lib/types";
import { decide, requestFull } from "../actions";
import { frameAspect } from "./slot-media";
import { BUSY, Hover, hole, inFrame, SlotChips, Tool, type ToolName, useAction } from "./slot-tools";

type Frame = "etsy" | "shopify";
type Zoom = { s: number; x: number; y: number }; // scale over the fitted size; offset of the image's centre, px
const FIT: Zoom = { s: 1, x: 0, y: 0 };
const STEP = 1.5;
const PILL = "flex items-center gap-1 rounded-full bg-overlay p-1.5 shadow-overlay";
const ETSY_SIZE = { landscape: "3000 × 2250", portrait: "2250 × 3000", square: "2250 × 2250" };

type Props = {
  productId: number;
  kind: "mural" | "pattern";
  renders: RenderView[];
  id: number; // the render shown
  editable: boolean;
  paused: boolean; // a tool's dialog is open over the viewer: the keys are its
  waitingFull: number[];
  onShow: (id: number) => void;
  onClose: () => void;
  onTool: (id: number, tool: ToolName) => void;
  onWaitFull: (id: number) => void;
};

export function Viewer(props: Props) {
  const { renders, id, onShow, onClose } = props;
  const slots = renders.filter((r) => r.status !== "empty");
  const i = slots.findIndex((r) => r.id === id);
  const r = slots[i];
  const [frame, setFrame] = useState<Frame | null>(null); // kept while stepping through the slots
  return (
    <Modal.Backdrop isOpen onOpenChange={(open) => !open && onClose()} className="bg-black">
      <Modal.Container size="full">
        <Modal.Dialog
          aria-label="Image viewer"
          // dark in either theme: HeroUI's dark tokens, plus the glass theme's dark accent (app/globals.css)
          className="dark viewer-dark h-dvh max-h-none w-full max-w-none gap-0 rounded-none bg-background p-0 text-foreground shadow-none"
        >
          {r && (
            // not keyed by slot: the controls stay mounted, so focus stays where it was while stepping
            <SlotView
              {...props}
              r={r}
              index={i}
              count={slots.length}
              frame={frame}
              onFrame={setFrame}
              prev={i > 0 ? () => onShow(slots[i - 1].id) : undefined}
              next={i < slots.length - 1 ? () => onShow(slots[i + 1].id) : undefined}
            />
          )}
        </Modal.Dialog>
      </Modal.Container>
    </Modal.Backdrop>
  );
}

function SlotView({
  productId,
  kind,
  r,
  index,
  count,
  editable,
  paused,
  waitingFull,
  frame,
  onFrame,
  prev,
  next,
  onTool,
  onWaitFull,
}: Props & {
  r: RenderView;
  index: number;
  count: number;
  frame: Frame | null;
  onFrame: (f: Frame | null) => void;
  prev?: () => void;
  next?: () => void;
}) {
  const { pending, error, run, clearError } = useAction();
  const stage = useRef<HTMLDivElement>(null);
  const size = useSize(stage);
  const [z, setZ] = useState(FIT);
  const [previewW, setPreviewW] = useState(0);
  const [fullReady, setFullReady] = useState<string | null>(null);
  const pointers = useRef(new Map<number, { x: number; y: number }>());
  const asked = useRef<string | null>(null); // the render (id and version) full size was asked for
  // a new slot: fit, its own preview and full size, no error from the last one
  const [slot, setSlot] = useState(r.id);
  if (slot !== r.id) {
    setSlot(r.id);
    setZ(FIT);
    setPreviewW(0);
    setFullReady(null);
    clearError();
  }

  const busy = BUSY.has(r.status);
  const shown = r.status === "done" || r.status === "qa_failed";
  const canEdit = editable && shown;
  const room = r.mockup_id ? `${roomLabel(r.room_type)} #${r.mockup_id}${r.crop ? " · close-up" : ""}` : "No room";

  // the image as large as fits the stage; 100% is one pixel of the full-size render per screen pixel
  const ar = frameAspect(r);
  const fit = size && (size.w / size.h > ar ? { w: size.h * ar, h: size.h } : { w: size.w, h: size.w / ar });
  const fullW = r.plate_size ? r.frame[2] * r.plate_size[0] : previewW || 1600;
  const actual = fit ? fullW / fit.w : 1;
  const maxS = Math.max(2, actual * 2);

  const clampZ = (s: number, x: number, y: number): Zoom => {
    if (!fit || !size) return FIT;
    const t = Math.min(Math.max(s, 1), maxS);
    // an image larger than the stage pans only as far as its edges; a smaller one stays centred
    const lim = (v: number, img: number, box: number) =>
      img > box ? Math.min(Math.max(v, (box - img) / 2), (img - box) / 2) : 0;
    return { s: t, x: lim(x, fit.w * t, size.w), y: lim(y, fit.h * t, size.h) };
  };
  // zoom to f(scale), keeping the point (px, py) from the stage's centre where it is
  const zoom = (f: (s: number) => number, px = 0, py = 0) =>
    setZ((c) => {
      const t = Math.min(Math.max(f(c.s), 1), maxS);
      return clampZ(t, px - (px - c.x) * (t / c.s), py - (py - c.y) * (t / c.s));
    });
  const fromCentre = (clientX: number, clientY: number): [number, number] => {
    const b = stage.current!.getBoundingClientRect();
    return [clientX - b.left - b.width / 2, clientY - b.top - b.height / 2];
  };

  const approve = () => run(() => decide(r.id, r.decision === "approved" ? "pending" : "approved"));
  const reject = () => run(() => decide(r.id, r.decision === "rejected" ? "pending" : "rejected"));
  const openFull = () =>
    r.full
      ? window.open(previewUrl(productId, r.full), "_blank", "noopener")
      : run(() => requestFull(r.id), () => onWaitFull(r.id));

  // the wheel zooms the image, not the page (a passive listener can't prevent scrolling)
  useEffect(() => {
    const el = stage.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const [px, py] = fromCentre(e.clientX, e.clientY);
      zoom((s) => s * Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.002)), px, py);
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  });

  useEffect(() => {
    if (paused) return;
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.metaKey || e.ctrlKey || e.altKey || t.closest("input, textarea")) return;
      const k = e.key.toLowerCase();
      // the view control moves by arrows too: they're its own once it has focus (a click hands focus back, below)
      if (k.startsWith("arrow") && t.closest("[role=radiogroup]")) return;
      if (k === "arrowleft") prev?.();
      else if (k === "arrowright") next?.();
      else if (k === "a" && editable && r.status === "done" && !pending) approve();
      else if (k === "r" && editable && !busy && !pending) reject();
      else if (k === "+" || k === "=") zoom((s) => s * STEP);
      else if (k === "-") zoom((s) => s / STEP);
      else if (k === "0") setZ(FIT);
      else if (k === "1") zoom(() => actual);
      else return;
      e.preventDefault();
      e.stopPropagation();
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  });

  // shown larger than the preview's own pixels: load the full-size render, asking for it once if there's none yet
  const previewSrc = r.preview ? previewUrl(productId, r.preview) : null;
  const fullSrc = r.full ? previewUrl(productId, r.full) : null;
  const needFull = !!fit && previewW > 0 && z.s * fit.w > previewW * 1.1;
  useEffect(() => {
    if (!needFull) return;
    if (!fullSrc) {
      if (asked.current !== `${r.id}:${r.version}` && shown && !busy && !waitingFull.includes(r.id)) {
        asked.current = `${r.id}:${r.version}`;
        run(() => requestFull(r.id), () => onWaitFull(r.id));
      }
      return;
    }
    if (fullReady === fullSrc) return;
    const img = new Image();
    img.onload = () => setFullReady(fullSrc);
    img.src = fullSrc;
    return () => {
      img.onload = null;
    };
  });
  const src = fullSrc && fullReady === fullSrc ? fullSrc : previewSrc;
  const loadingFull = needFull && src !== fullSrc;

  const box = frame && r.crops[frame] ? inFrame(r.crops[frame], r.frame) : null;

  return (
    <div className="flex h-dvh flex-col">
      <header className="flex items-start justify-between gap-4 px-4 pt-4 pb-3 sm:px-6">
        <div className="flex min-w-0 flex-col gap-0.5">
          <p className="text-xs text-muted tabular-nums">
            {index + 1} of {count}
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-semibold">
              {r.slot} · {r.label}
            </h2>
            <SlotChips r={r} />
            {!editable && r.decision !== "pending" && (
              <Chip size="sm" variant="soft" color={DECISION_COLOR[r.decision]}>
                {r.decision === "approved" ? "Approved" : "Rejected"}
              </Chip>
            )}
          </div>
          <div className="flex items-center gap-1 text-sm">
            {room}
            {r.reason && (
              <Hover label="Why this room" tip={r.reason}>
                <CircleInfo className="size-3.5 text-muted" />
              </Hover>
            )}
          </div>
          {r.status === "qa_failed" && (
            <p className="text-sm text-danger">
              QA failed: {(r.qa.reasons ?? []).map((x) => QA_LABEL[x] ?? x).join(", ")}. Swap the room or reject it.
            </p>
          )}
          {error && <p className="text-sm text-danger">{error}</p>}
        </div>
        <Hint label="Close" k="Esc">
          <Button isIconOnly variant="tertiary" slot="close" aria-label="Close" className="shrink-0">
            <Xmark />
          </Button>
        </Hint>
      </header>

      <div
        ref={stage}
        tabIndex={-1}
        className={`relative min-h-0 flex-1 touch-none overflow-hidden outline-none select-none ${
          z.s > 1 ? "cursor-grab active:cursor-grabbing" : "cursor-zoom-in"
        }`}
        onPointerDown={(e) => {
          if ((e.target as HTMLElement).closest("button")) return; // the arrows keep their own presses
          e.currentTarget.setPointerCapture(e.pointerId);
          pointers.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
        }}
        onPointerMove={(e) => {
          const ps = pointers.current;
          const last = ps.get(e.pointerId);
          if (!last) return;
          if (ps.size === 1) {
            const [dx, dy] = [e.clientX - last.x, e.clientY - last.y];
            setZ((c) => clampZ(c.s, c.x + dx, c.y + dy));
          } else if (ps.size === 2) {
            // pinch: the change in distance between the two fingers, about their midpoint
            const other = [...ps.entries()].find(([pid]) => pid !== e.pointerId)![1];
            const d0 = Math.hypot(last.x - other.x, last.y - other.y);
            const d1 = Math.hypot(e.clientX - other.x, e.clientY - other.y);
            const [px, py] = fromCentre((e.clientX + other.x) / 2, (e.clientY + other.y) / 2);
            if (d0 > 0) zoom((s) => (s * d1) / d0, px, py);
          }
          ps.set(e.pointerId, { x: e.clientX, y: e.clientY });
        }}
        onPointerUp={(e) => pointers.current.delete(e.pointerId)}
        onPointerCancel={(e) => pointers.current.delete(e.pointerId)}
        onDoubleClick={(e) => {
          if ((e.target as HTMLElement).closest("button")) return;
          if (z.s > 1.01) return setZ(FIT);
          const [px, py] = fromCentre(e.clientX, e.clientY);
          zoom(() => Math.max(2, actual), px, py);
        }}
      >
        {fit && src && (
          <div
            className="absolute top-1/2 left-1/2"
            style={{
              width: fit.w,
              height: fit.h,
              transform: `translate(-50%, -50%) translate(${z.x}px, ${z.y}px) scale(${z.s})`,
            }}
          >
            {/* eslint-disable-next-line @next/next/no-img-element -- our own preview or full-size render */}
            <img
              src={src}
              alt={`Slot ${r.slot}: ${r.label}, ${room}`}
              draggable={false}
              className="size-full"
              onLoad={(e) => src === previewSrc && setPreviewW(e.currentTarget.naturalWidth)}
            />
            {box && (
              <>
                <div className="absolute inset-0 bg-black/55" style={{ clipPath: hole(...box) }} />
                <div
                  className="absolute"
                  style={{
                    left: `${box[0] * 100}%`,
                    top: `${box[1] * 100}%`,
                    width: `${box[2] * 100}%`,
                    height: `${box[3] * 100}%`,
                    outline: `${2 / z.s}px solid white`,
                  }}
                >
                  <span
                    className="absolute top-0 left-0 origin-top-left bg-black/60 px-2 py-1 text-xs whitespace-nowrap text-white tabular-nums"
                    style={{ transform: `scale(${1 / z.s})` }}
                  >
                    {frame === "etsy" ? `Etsy · ${ETSY_SIZE[r.etsy_shape ?? "landscape"]}` : "Shopify · 2048 × 2048"}
                  </span>
                </div>
              </>
            )}
          </div>
        )}
        {busy && <div className="halftone" />}
        {loadingFull && (
          <div className={`${PILL} absolute top-3 left-1/2 -translate-x-1/2 gap-2 px-3 text-sm`}>
            <Spinner size="sm" />
            Loading full size
          </div>
        )}
        <Hint label="Previous" k="←" className="absolute top-1/2 left-3 -translate-y-1/2 sm:left-6">
          <Button isIconOnly variant="tertiary" aria-label="Previous" isDisabled={!prev} onPress={prev}>
            <ChevronLeft />
          </Button>
        </Hint>
        <Hint label="Next" k="→" className="absolute top-1/2 right-3 -translate-y-1/2 sm:right-6">
          <Button isIconOnly variant="tertiary" aria-label="Next" isDisabled={!next} onPress={next}>
            <ChevronRight />
          </Button>
        </Hint>
      </div>

      <footer className="flex flex-wrap items-center justify-center gap-2 px-4 pt-3 pb-4">
        <div className={PILL}>
          <Tool label="Zoom out" k="−" isDisabled={z.s <= 1} onPress={() => zoom((s) => s / STEP)}>
            <Minus />
          </Tool>
          <span className="w-14 text-center text-sm tabular-nums">{Math.round((z.s * 100) / actual)}%</span>
          <Tool label="Zoom in" k="+" isDisabled={z.s >= maxS} onPress={() => zoom((s) => s * STEP)}>
            <Plus />
          </Tool>
          {/* on phones, pinch and double-tap do these */}
          <Hint label="Fit to screen" k="0">
            <Button size="sm" variant="ghost" className="hidden sm:inline-flex" onPress={() => setZ(FIT)}>
              Fit
            </Button>
          </Hint>
          <Hint label="Actual pixels" k="1">
            <Button size="sm" variant="ghost" className="hidden sm:inline-flex" onPress={() => zoom(() => actual)}>
              100%
            </Button>
          </Hint>
        </div>

        {/* a click hands focus back to the image, so the arrow keys go on stepping through the slots */}
        <div className={PILL} onPointerUp={() => stage.current?.focus({ preventScroll: true })}>
          <Segment
            aria-label="View"
            size="sm"
            variant="ghost"
            selectedKey={frame ?? "whole"}
            onSelectionChange={(k) => onFrame(k === "whole" ? null : (k as Frame))}
          >
            <Segment.Item id="whole">Whole</Segment.Item>
            <Segment.Item id="etsy" isDisabled={!r.crops.etsy}>
              Etsy
            </Segment.Item>
            <Segment.Item id="shopify" isDisabled={!r.crops.shopify}>
              Shopify
            </Segment.Item>
          </Segment>
        </div>

        {editable && (
          <div className={PILL}>
            <Hint label={r.decision === "approved" ? "Back to pending" : "Approve"} k="A">
              <Button
                size="sm"
                variant={r.decision === "approved" ? "primary" : "secondary"}
                isDisabled={r.status !== "done"}
                isPending={pending}
                onPress={approve}
              >
                {r.decision === "approved" ? "Approved" : "Approve"}
              </Button>
            </Hint>
            <Hint label={r.decision === "rejected" ? "Back to pending" : "Reject"} k="R">
              <Button
                size="sm"
                variant={r.decision === "rejected" ? "danger" : "danger-soft"}
                isDisabled={busy}
                isPending={pending}
                onPress={reject}
              >
                {r.decision === "rejected" ? "Rejected" : "Reject"}
              </Button>
            </Hint>
            <Separator orientation="vertical" className="mx-1 h-5" />
            <Tool label="Swap room" isDisabled={!r.alternatives.length || busy} onPress={() => onTool(r.id, "swap")}>
              <ArrowRightArrowLeft />
            </Tool>
            {kind === "mural" ? (
              <Tool label="Move the mural" isDisabled={!canEdit} onPress={() => onTool(r.id, "move")}>
                <Hand />
              </Tool>
            ) : (
              <Tool label="Pattern scale" isDisabled={!canEdit} onPress={() => onTool(r.id, "scale")}>
                <ArrowsExpandHorizontal />
              </Tool>
            )}
            <Tool label="Crops" isDisabled={!canEdit} onPress={() => onTool(r.id, "crops")}>
              <Crop />
            </Tool>
            <Tool
              label={r.full ? "Open full size in a new tab" : "Full size in a new tab"}
              isDisabled={!shown || busy}
              isPending={waitingFull.includes(r.id) && !r.full}
              onPress={openFull}
            >
              <ArrowUpRightFromSquare />
            </Tool>
          </div>
        )}
      </footer>
    </div>
  );
}

// A tooltip naming a control, with its key. The control goes straight inside Tooltip (no extra focusable wrapper).
function Hint({
  label,
  k,
  className,
  children,
}: {
  label: string;
  k?: string;
  className?: string;
  children: ReactElement;
}) {
  const tip: ReactNode = (
    <Tooltip.Content className="flex items-center gap-2">
      {label}
      {k && (
        <Kbd>
          <Kbd.Content>{k}</Kbd.Content>
        </Kbd>
      )}
    </Tooltip.Content>
  );
  return className ? (
    <div className={className}>
      <Tooltip>
        {children}
        {tip}
      </Tooltip>
    </div>
  ) : (
    <Tooltip>
      {children}
      {tip}
    </Tooltip>
  );
}

function useSize(ref: RefObject<HTMLDivElement | null>) {
  const [size, setSize] = useState<{ w: number; h: number } | null>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setSize({ w: e.contentRect.width, h: e.contentRect.height }));
    ro.observe(el);
    return () => ro.disconnect();
  }, [ref]);
  return size;
}
