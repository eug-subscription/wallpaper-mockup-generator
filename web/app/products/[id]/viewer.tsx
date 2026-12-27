"use client";
// The image viewer (HANDOVER §7.2): one slot's render on a dark screen, zoomed and panned, the slots in turn, its
// decision and tools (in popovers over the toolbar). Zooming past the 1600 px preview loads the full-size render (the
// frame at the plate's resolution) and swaps it in. On Etsy or Shopify the export's frame is dragged to reposition it,
// and Etsy's shape is chosen. Swap turns it into a picker: candidate rooms in a strip, the one looked at shown big with
// this product's design. Keys: ← → slots (in Swap, rooms), A approve, R reject, + − zoom, 0 fit, 1 100%, Esc close
// (in Swap, keep the current room).
import {
  ArrowRightArrowLeft,
  ArrowsExpandHorizontal,
  ArrowUpRightFromSquare,
  ChevronLeft,
  ChevronRight,
  CircleInfo,
  Hand,
  Minus,
  Plus,
  Xmark,
} from "@gravity-ui/icons";
import { Segment } from "@heroui-pro/react";
import { Button, Kbd, Modal, Popover, Separator, Spinner, Tag, TagGroup, Tooltip } from "@heroui/react";
import { type ReactElement, type ReactNode, type RefObject, useEffect, useRef, useState } from "react";
import { Hover } from "@/lib/hover";
import { QA_LABEL, roomLabel } from "@/lib/product-display";
import { settle } from "@/lib/settle";
import { fileUrl, previewUrl, type EtsyShape, type RenderView, type SlotChoices, type SwapChoice, type Tagged } from "@/lib/types";
import { decide, moveCrop, requestFull, setEtsyShape, setRepeat, slotChoices, swap, tryRooms } from "../actions";
import { frameAspect } from "./slot-media";
import {
  BUSY,
  DecisionChip,
  hole,
  inFrame,
  MoveControls,
  ScalePanel,
  SlotChips,
  Tool,
  type ToolName,
  useAction,
} from "./slot-tools";

export type Frame = "etsy" | "shopify";
type Zoom = { s: number; x: number; y: number }; // scale over the fitted size; offset of the image's centre, px
const FIT: Zoom = { s: 1, x: 0, y: 0 };
const STEP = 1.5;
const PILL = "flex items-center gap-1 rounded-full bg-overlay p-1.5 shadow-overlay";
const ETSY_SIZE = { landscape: "3000 × 2250", portrait: "2250 × 3000", square: "2250 × 2250" };
const SHAPES: { id: EtsyShape; label: string }[] = [
  { id: "landscape", label: "4:3" },
  { id: "portrait", label: "3:4" },
  { id: "square", label: "Square" },
];
const FULL = 0.995; // a box this share of the frame's width or height can't move that way
const TRY_WAIT_MS = 3 * 60_000; // Swap stops waiting for previews when none has come for this long (a lost job)

type Props = {
  product: Tagged;
  kind: "mural" | "pattern";
  renders: RenderView[];
  id: number; // the render shown
  editable: boolean;
  initial?: Frame | "swap"; // opened on an export's frame (the card's frames button), or in Swap
  pool?: string; // the rooms the picker chose from, for the "Next best" chip
  waitsFull: (r: RenderView) => boolean;
  onShow: (id: number) => void;
  onClose: () => void;
  onWaitFull: (r: RenderView) => void;
};

export function Viewer(props: Props) {
  const { renders, id, onShow, onClose } = props;
  const slots = renders.filter((r) => r.status !== "empty");
  const i = slots.findIndex((r) => r.id === id);
  const r = slots[i];
  // kept while stepping through the slots
  const [frame, setFrame] = useState<Frame | null>(props.initial === "swap" ? null : (props.initial ?? null));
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
  product,
  kind,
  r,
  index,
  count,
  editable: productEditable,
  initial,
  pool,
  waitsFull,
  frame,
  onFrame,
  prev,
  next,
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
  const { pending, error, run, tab, clearError } = useAction();
  const stage = useRef<HTMLDivElement>(null);
  const size = useSize(stage);
  const [z, setZ] = useState(FIT);
  const [previewW, setPreviewW] = useState(0);
  const [fullReady, setFullReady] = useState<string | null>(null);
  const pointers = useRef(new Map<number, { x: number; y: number }>());
  const asked = useRef<string | null>(null); // the render (id and version) full size was asked for
  const [open, setOpen] = useState<ToolName | null>(null); // a tool's popover: the keys are its
  // a frame dropped where it shows until its saved box arrives; `at` names the box it was dragged from
  const [moved, setMoved] = useState<{ at: string; pos: [number, number] } | null>(null);
  const dragging = useRef<{ x: number; y: number; left: number; top: number } | null>(null);
  // Swap (owner, 10 Dec 2026): `pick` is the room looked at (null: the current one; unset: none yet, so the best is
  // picked when the candidates arrive); `all` after Show more; `kind` a room-type filter
  type Swapping = { pick?: number | null; all: boolean; kind: string | null };
  const [swapping, setSwapping] = useState<Swapping | null>(
    initial === "swap" && productEditable && !r.saved && r.alternatives.length ? { all: false, kind: null } : null,
  );
  const [choices, setChoices] = useState<SlotChoices | null>(null);
  const [tried, setTried] = useState<number[]>([]); // rooms whose previews were asked for, and not given up on
  const [tryError, setTryError] = useState<string | null>(null); // why previews were given up on
  const [nat, setNat] = useState<{ src: string; w: number; h: number } | null>(null); // the picture's own size
  // a new slot: fit, its own preview and full size, no error, popover or Swap from the last one
  const [slot, setSlot] = useState(r.id);
  if (slot !== r.id) {
    setSlot(r.id);
    setZ(FIT);
    setPreviewW(0);
    setFullReady(null);
    setOpen(null);
    setMoved(null);
    setSwapping(null);
    setChoices(null);
    setTried([]);
    setTryError(null);
    clearError();
  }

  const busy = BUSY.has(r.status);
  const shown = r.status === "done" || r.status === "qa_failed";
  const editable = productEditable && !r.saved; // an image in Drive can't change
  const canEdit = editable && shown;
  const room = r.mockup_id ? `${roomLabel(r.room_type)} #${r.mockup_id}${r.crop ? " · close-up" : ""}` : "No room";

  // Swap's candidates, as filtered; the one looked at, and its preview with the design once made
  const swapOn = swapping !== null;
  const all = swapping?.all ?? false;
  const listed = (choices?.choices ?? []).filter((c) => !swapping?.kind || c.room_type === swapping.kind);
  const kinds = [...new Set((choices?.choices ?? []).map((c) => c.room_type).filter((k): k is string => !!k))];
  const picked = swapping?.pick ? choices?.choices.find((c) => c.mockup_id === swapping.pick) : undefined;
  const waiting = (choices?.choices ?? []).filter((c) => tried.includes(c.mockup_id) && !c.try && !c.failed).length;
  const trySrc = picked?.try ? previewUrl(product, picked.try) : null;
  const plateSrc = // under the wave
    picked && !picked.try
      ? fileUrl({ id: picked.mockup_id, tag: product.tag, prepared_at: picked.prepared_at }, "preview_plate.jpg")
      : null;
  // the room looked at has no preview and none is being made: it failed, or was given up on (picking it asks again)
  const pickedFailed = !!picked && !picked.try && (picked.failed || !tried.includes(picked.mockup_id));
  const shownRoom = picked ? `${roomLabel(picked.room_type)} #${picked.mockup_id}` : room;
  // previews asked for that won't come: not waited for (they used to spin for ever), and why
  const giveUp = (ids: number[] | "all", why: string) => {
    setTried((t) => (ids === "all" ? [] : t.filter((i) => !ids.includes(i))));
    setTryError(why);
  };
  const askFor = (ids: number[]) => {
    if (!ids.length) return;
    setTried((t) => [...new Set([...t, ...ids])]);
    // a failed one asked again is being made: waited for, so the page looks for it (it said "couldn't be shown" for
    // good; codebase review audit 2)
    setChoices(
      (cur) =>
        cur && { ...cur, choices: cur.choices.map((c) => (ids.includes(c.mockup_id) ? { ...c, failed: false } : c)) },
    );
    setTryError(null);
    void settle(tryRooms(tab, r.id, ids)).then((res) => !res.ok && giveUp(ids, res.error));
  };
  const pickRoom = (c: SwapChoice | null) => {
    setSwapping((s) => s && { ...s, pick: c ? c.mockup_id : null });
    setZ(FIT);
    if (c && !c.try && (c.failed || !tried.includes(c.mockup_id))) askFor([c.mockup_id]);
  };
  const stepRoom = (d: number) => {
    const ids = [null, ...listed.map((c) => c.mockup_id)];
    const to = ids[Math.min(Math.max(ids.indexOf(swapping?.pick ?? null) + d, 0), ids.length - 1)];
    pickRoom(listed.find((c) => c.mockup_id === to) ?? null);
  };
  const takeRoom = () => picked && run(() => swap(tab, r.id, picked.mockup_id), () => setSwapping(null));
  const startSwap = () => {
    setChoices(null);
    setTryError(null);
    setSwapping({ all: false, kind: null });
  };

  // the candidates when Swap opens, all of them on Show more; the best ones' previews are made straight away, so
  // stepping through them is quick
  useEffect(() => {
    if (!swapOn) return;
    let live = true;
    void settle(slotChoices(tab, r.id, all)).then((res) => {
      if (!live) return;
      if (!res.ok) return setTryError(res.error);
      const c = res.data;
      setChoices(c);
      if (all) return;
      const best = c.choices.filter((x) => !x.try && !x.failed).map((x) => x.mockup_id);
      if (best.length) {
        setTried((t) => [...new Set([...t, ...best])]);
        void settle(tryRooms(tab, r.id, best)).then((res) => live && !res.ok && giveUp(best, res.error));
      }
      setSwapping((sw) => (sw && sw.pick === undefined ? { ...sw, pick: c.choices[0]?.mockup_id ?? null } : sw));
    });
    return () => {
      live = false;
    };
  }, [swapOn, all, r.id, tab]);
  // while previews are being made, look again every 1.5 s, until none has come for TRY_WAIT_MS
  useEffect(() => {
    if (!swapOn || !waiting) return;
    const since = Date.now(); // the effect starts again each time a preview comes
    const t = setInterval(() => {
      if (Date.now() - since > TRY_WAIT_MS) {
        clearInterval(t);
        giveUp("all", "The previews are taking too long. Pick a room to ask again.");
        return;
      }
      void settle(slotChoices(tab, r.id, all)).then((res) => {
        if (res.ok) setChoices(res.data);
        else if (res.stale || res.to) giveUp("all", res.error); // refused: it would be each time
      });
    }, 1500);
    return () => clearInterval(t);
  }, [swapOn, all, waiting, r.id, tab]);

  // the image as large as fits the stage; 100% is one pixel of the full-size render per screen pixel (in Swap, of
  // the candidate's preview)
  const candidateSrc = swapping?.pick ? (trySrc ?? plateSrc) : null;
  const ar = nat && candidateSrc && nat.src === candidateSrc ? nat.w / nat.h : frameAspect(r);
  const fit = size && (size.w / size.h > ar ? { w: size.h * ar, h: size.h } : { w: size.w, h: size.w / ar });
  const fullW = swapping ? (nat?.w ?? 1600) : r.plate_size ? r.frame[2] * r.plate_size[0] : previewW || 1600;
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

  const approve = () => run(() => decide(tab, r.id, r.decision === "approved" ? "pending" : "approved"));
  const reject = () => run(() => decide(tab, r.id, r.decision === "rejected" ? "pending" : "rejected"));
  const openFull = () =>
    r.full
      ? window.open(previewUrl(product, r.full), "_blank", "noopener")
      : run(() => requestFull(tab, r.id), () => onWaitFull(r));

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
    if (open) return;
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.metaKey || e.ctrlKey || e.altKey || t.closest("input, textarea")) return;
      const k = e.key.toLowerCase();
      // the view control and Swap's room types move by arrows too: they're theirs once focused
      if (k.startsWith("arrow") && t.closest("[role=radiogroup], [role=grid]")) return;
      if (swapping) {
        if (k === "escape") setSwapping(null);
        else if (k === "arrowleft" || k === "arrowright") stepRoom(k === "arrowleft" ? -1 : 1);
        else if (k === "+" || k === "=") zoom((s) => s * STEP);
        else if (k === "-") zoom((s) => s / STEP);
        else if (k === "0") setZ(FIT);
        else return;
        e.preventDefault();
        e.stopPropagation();
        return;
      }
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
  const previewSrc = r.preview ? previewUrl(product, r.preview) : null;
  const fullSrc = r.full ? previewUrl(product, r.full) : null;
  const needFull = !swapping && !!fit && previewW > 0 && z.s * fit.w > previewW * 1.1;
  useEffect(() => {
    if (!needFull) return;
    if (!fullSrc) {
      if (asked.current !== `${r.id}:${r.version}` && shown && !busy && !waitsFull(r) && !r.full_failed) {
        asked.current = `${r.id}:${r.version}`;
        run(() => requestFull(tab, r.id), () => onWaitFull(r));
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
  const src = swapping?.pick ? candidateSrc : fullSrc && fullReady === fullSrc ? fullSrc : previewSrc;
  // spun for only while it's loading or being made; one that failed is said (it spun for good while zoomed in;
  // codebase review audit 2)
  const loadingFull = needFull && (fullSrc ? fullReady !== fullSrc : waitsFull(r));
  const fullFailed = needFull && !fullSrc && r.full_failed;

  // the export's frame: a fixed-size box of its shape, dragged along the way it's free to move
  const saved = frame && !swapping ? r.crops[frame] : null;
  const at = saved ? `${frame}:${saved.join()}` : "";
  const base = saved ? inFrame(saved, r.frame) : null;
  const box = base && (moved?.at === at ? ([...moved.pos, base[2], base[3]] as const) : base);
  const freeX = !!base && base[2] < FULL;
  const freeY = !!base && base[3] < FULL;
  const draggable = canEdit && (freeX || freeY);
  const movable = draggable && !busy && !pending;
  const dropFrame = (pos: [number, number]) => {
    const [fx, fy, fw, fh] = r.frame;
    const platform = frame!;
    run(async () => {
      const res = await settle(moveCrop(tab, r.id, platform, [fx + pos[0] * fw, fy + pos[1] * fh]));
      if (!res.ok) setMoved(null); // back where it was
      return res;
    });
  };

  return (
    <div className="flex h-dvh flex-col">
      <header className="flex items-start justify-between gap-4 px-4 pt-4 pb-3 sm:px-6">
        <div className="flex min-w-0 flex-col gap-0.5">
          <p className="text-xs text-muted tabular-nums">{swapping ? "Swap room" : `${index + 1} of ${count}`}</p>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-semibold">
              {r.slot} · {r.label}
            </h2>
            <SlotChips r={r} pool={pool} />
            {!editable && r.decision !== "pending" && <DecisionChip r={r} />}
          </div>
          <div className="flex flex-wrap items-center gap-1 text-sm">
            {shownRoom}
            {(picked ? picked.summary : r.reason) && (
              <Hover label={picked ? "About this room" : "Why this room"} tip={picked ? picked.summary : r.reason}>
                <CircleInfo className="size-3.5 text-muted" />
              </Hover>
            )}
            {swapping && <span className="text-muted">· {picked ? `instead of ${room}` : "the current room"}</span>}
          </div>
          {r.status === "qa_failed" && (
            <p className="text-sm text-danger">
              QA failed: {(r.qa.reasons ?? []).map((x) => QA_LABEL[x] ?? x).join(", ")}. Swap the room or reject it.
            </p>
          )}
          {/* Swap's own message only in Swap: it stayed on the slot once Swap closed */}
          {(error || (swapping && tryError)) && <p className="text-sm text-danger">{error ?? tryError}</p>}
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
              alt={`Slot ${r.slot}: ${r.label}, ${shownRoom}`}
              draggable={false}
              // in Swap, the cleaned room shows faintly while its preview is made
              className={`size-full object-contain ${src === plateSrc ? "opacity-40" : ""}`}
              onLoad={(e) => {
                const img = e.currentTarget;
                if (src === previewSrc) setPreviewW(img.naturalWidth);
                setNat({ src: img.getAttribute("src") ?? "", w: img.naturalWidth, h: img.naturalHeight });
              }}
            />
            {box && (
              <>
                <div className="absolute inset-0 bg-black/55" style={{ clipPath: hole(...box) }} />
                <div
                  className={`absolute ${
                    movable ? (freeX && freeY ? "cursor-move" : freeX ? "cursor-ew-resize" : "cursor-ns-resize") : ""
                  }`}
                  style={{
                    left: `${box[0] * 100}%`,
                    top: `${box[1] * 100}%`,
                    width: `${box[2] * 100}%`,
                    height: `${box[3] * 100}%`,
                    outline: `${2 / z.s}px solid white`,
                  }}
                  onPointerDown={(e) => {
                    if (!movable) return; // the image pans as usual
                    e.stopPropagation();
                    e.currentTarget.setPointerCapture(e.pointerId);
                    dragging.current = { x: e.clientX, y: e.clientY, left: box[0], top: box[1] };
                  }}
                  onPointerMove={(e) => {
                    const d = dragging.current;
                    if (!d || !fit || !base) return;
                    // screen px to shares of the frame, at the current zoom; the box stays inside the frame
                    const to = (v: number, px: number, img: number, size: number) =>
                      Math.min(Math.max(v + px / (img * z.s), 0), 1 - size);
                    setMoved({
                      at,
                      pos: [to(d.left, e.clientX - d.x, fit.w, base[2]), to(d.top, e.clientY - d.y, fit.h, base[3])],
                    });
                  }}
                  onPointerUp={() => {
                    const d = dragging.current;
                    dragging.current = null;
                    if (!d || moved?.at !== at) return;
                    const far = Math.abs(moved.pos[0] - d.left) + Math.abs(moved.pos[1] - d.top);
                    if (far > 0.001) dropFrame(moved.pos); // a click without a drag saves nothing
                  }}
                >
                  <span
                    className="absolute top-0 left-0 origin-top-left bg-black/60 px-2 py-1 text-xs whitespace-nowrap text-white tabular-nums"
                    style={{ transform: `scale(${1 / z.s})` }}
                  >
                    {frame === "etsy" ? `Etsy · ${ETSY_SIZE[r.etsy_shape ?? "landscape"]}` : "Shopify · 2048 × 2048"}
                    {draggable && " · drag to move"}
                  </span>
                </div>
              </>
            )}
          </div>
        )}
        {(swapping?.pick ? !!plateSrc && !pickedFailed : busy) && <div className="halftone" />}
        {frame === "etsy" && canEdit && (
          // over the image, so the toolbar doesn't shift; a click hands focus back, as on the view control
          <div
            className={`${PILL} absolute bottom-3 left-1/2 -translate-x-1/2`}
            onPointerDown={(e) => e.stopPropagation()}
            onPointerUp={() => stage.current?.focus({ preventScroll: true })}
            onDoubleClick={(e) => e.stopPropagation()}
          >
            {r.lead ? (
              // the listing's first photo has no choice: said where the choice would be
              <span className="px-2.5 py-1 text-sm whitespace-nowrap">
                4:3 <span className="text-muted">· always for first photo</span>
              </span>
            ) : (
              <Segment
                aria-label="Etsy shape"
                size="sm"
                variant="ghost"
                isDisabled={busy || pending}
                selectedKey={r.etsy_shape ?? "landscape"}
                onSelectionChange={(k) => run(() => setEtsyShape(tab, r.id, k as EtsyShape))}
              >
                {SHAPES.map((s) => (
                  <Segment.Item key={s.id} id={s.id}>
                    {s.label}
                  </Segment.Item>
                ))}
              </Segment>
            )}
          </div>
        )}
        {(loadingFull || fullFailed || plateSrc) && (
          <div className={`${PILL} absolute top-3 left-1/2 -translate-x-1/2 gap-2 px-3 text-sm`}>
            {pickedFailed ? (
              <span className="text-danger">This room couldn&apos;t be shown</span>
            ) : fullFailed ? (
              <span className="text-danger">Full size failed</span>
            ) : (
              <>
                <Spinner size="sm" />
                {plateSrc ? "Hanging the wallpaper in this room" : "Loading full size"}
              </>
            )}
          </div>
        )}
        {!swapping && (
          <>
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
          </>
        )}
      </div>

      {swapping && (
        // Swap's candidates: the current room first, then the best ones; Show more lists every one, by room type
        <div
          className="flex flex-col gap-2 px-4 pt-3 sm:px-6"
          onPointerUp={() => stage.current?.focus({ preventScroll: true })}
        >
          {all && kinds.length > 1 && (
            <TagGroup
              aria-label="Room type"
              selectionMode="single"
              size="sm"
              selectedKeys={[swapping.kind ?? "all"]}
              onSelectionChange={(keys) => {
                const k = [...keys][0];
                setSwapping((sw) => sw && { ...sw, kind: k === undefined || k === "all" ? null : String(k) });
              }}
            >
              <TagGroup.List>
                <Tag id="all">All</Tag>
                {kinds.map((k) => (
                  <Tag key={k} id={k}>
                    {roomLabel(k)}
                  </Tag>
                ))}
              </TagGroup.List>
            </TagGroup>
          )}
          <div className="flex items-start gap-2 overflow-x-auto pb-1">
            <RoomButton label="Current" src={previewSrc} on={swapping.pick === null} onPress={() => pickRoom(null)} />
            {listed.map((c) => (
              <RoomButton
                key={c.mockup_id}
                label={`${roomLabel(c.room_type)} #${c.mockup_id}`}
                src={
                  c.try
                    ? previewUrl(product, c.try)
                    : fileUrl({ id: c.mockup_id, tag: product.tag, prepared_at: c.prepared_at }, c.thumb)
                }
                on={swapping.pick === c.mockup_id}
                working={tried.includes(c.mockup_id) && !c.try && !c.failed}
                onPress={() => pickRoom(c)}
              />
            ))}
            {!all && choices && choices.total > choices.choices.length && (
              <Button
                size="sm"
                variant="tertiary"
                className="shrink-0 self-center"
                onPress={() => setSwapping((sw) => sw && { ...sw, all: true })}
              >
                Show all {choices.total}
              </Button>
            )}
          </div>
        </div>
      )}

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

        {swapping && (
          <div className={PILL}>
            <Hint label="Keep the current room" k="Esc">
              <Button size="sm" variant="ghost" onPress={() => setSwapping(null)}>
                Keep current
              </Button>
            </Hint>
            <Button size="sm" isDisabled={!picked} isPending={pending} onPress={takeRoom}>
              Use this room
            </Button>
          </div>
        )}

        {/* a click hands focus back to the image, so the arrow keys go on stepping through the slots */}
        <div
          className={`${PILL} ${swapping ? "hidden" : ""}`}
          onPointerUp={() => stage.current?.focus({ preventScroll: true })}
        >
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

        {editable && !swapping && (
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
            <Tool label="Swap room" isDisabled={!r.alternatives.length || busy} onPress={startSwap}>
              <ArrowRightArrowLeft />
            </Tool>
            {kind === "mural" ? (
              <PopTool
                name="move"
                label="Move the mural"
                icon={<Hand />}
                isDisabled={!canEdit}
                open={open}
                onOpen={setOpen}
                className="w-96"
              >
                <MoveControls r={r} pending={pending} run={run} />
              </PopTool>
            ) : (
              <PopTool
                name="scale"
                label="Pattern scale"
                icon={<ArrowsExpandHorizontal />}
                isDisabled={!canEdit}
                open={open}
                onOpen={setOpen}
                className="w-96"
              >
                <ScalePanel r={r} pending={pending} onApply={(v) => run(() => setRepeat(tab, r.id, v))} />
              </PopTool>
            )}
            <Tool
              label={
                r.full
                  ? "Open full size in a new tab"
                  : r.full_failed
                    ? "Full size failed: try again"
                    : "Full size in a new tab"
              }
              isDisabled={!shown || busy}
              isPending={waitsFull(r)}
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

// A tool's button that opens its panel in a popover above the toolbar, dark like the viewer (it's portalled outside
// it), so the image stays in view and updates behind it.
function PopTool({
  name,
  label,
  icon,
  isDisabled,
  open,
  onOpen,
  className,
  children,
}: {
  name: ToolName;
  label: string;
  icon: ReactNode;
  isDisabled: boolean;
  open: ToolName | null;
  onOpen: (name: ToolName | null) => void;
  className: string;
  children: ReactNode;
}) {
  return (
    <Popover isOpen={open === name} onOpenChange={(o) => onOpen(o ? name : null)}>
      <Tool label={label} isDisabled={isDisabled}>
        {icon}
      </Tool>
      <Popover.Content
        placement="top"
        offset={12}
        className={`dark viewer-dark max-w-[calc(100vw-1.5rem)] text-foreground ${className}`}
      >
        <Popover.Dialog aria-label={label} className="grid max-h-[inherit] gap-3 overflow-y-auto p-4">
          <Popover.Heading className="text-sm font-medium">{label}</Popover.Heading>
          {children}
        </Popover.Dialog>
      </Popover.Content>
    </Popover>
  );
}

// A room in Swap's strip: its picture (the preview with the design once made, else the cleaned room) and its name.
function RoomButton({
  label,
  src,
  on,
  working = false,
  onPress,
}: {
  label: string;
  src: string | null;
  on: boolean;
  working?: boolean;
  onPress: () => void;
}) {
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={onPress}
      className="group flex w-28 shrink-0 cursor-[var(--cursor-interactive)] flex-col gap-1 rounded-lg text-left outline-none"
    >
      <span
        className={`relative block aspect-[4/3] overflow-hidden rounded-lg bg-surface-secondary ring-2 group-focus-visible:ring-focus ${
          on ? "ring-accent" : "ring-transparent"
        }`}
      >
        {/* eslint-disable-next-line @next/next/no-img-element -- our own previews and thumbnails */}
        {src && <img src={src} alt="" loading="lazy" draggable={false} className="size-full object-cover" />}
        {working && (
          <span className="absolute inset-0 flex items-center justify-center bg-black/40">
            <Spinner size="sm" />
          </span>
        )}
      </span>
      <span className={`truncate text-xs ${on ? "text-foreground" : "text-muted"}`}>{label}</span>
    </button>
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
