"use client";
// A slot's tools (swap, move or scale, crops), opened from its card or from the image viewer, and the helpers both use.
import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp } from "@gravity-ui/icons";
import { Segment } from "@heroui-pro/react";
import { Button, Chip, Kbd, Label, Modal, NumberField, Popover, Tooltip } from "@heroui/react";
import { useRouter } from "next/navigation";
import { type ComponentProps, type ReactNode, useRef, useState, useSyncExternalStore, useTransition } from "react";
import { roomLabel } from "@/lib/product-display";
import { previewUrl, type ActionResult, type Box, type EtsyShape, type RenderView } from "@/lib/types";
import { inCm } from "@/lib/units";
import { moveCrop, moveMural, setEtsyShape, setRepeat, swap } from "../actions";

export type ToolName = "swap" | "move" | "scale" | "crops";
export type Run = (fn: () => Promise<ActionResult>, then?: () => void) => void;

export const BUSY = new Set(["queued", "rendering"]);

export function useAction() {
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
  return { pending, error, run, clearError: () => setError(null) };
}

// An icon-only button, named by its tooltip, with its key if it has one.
export function Tool({ label, k, ...props }: { label: string; k?: string } & ComponentProps<typeof Button>) {
  return (
    <Tooltip>
      <Button isIconOnly size="sm" variant="ghost" aria-label={label} {...props} />
      <Tooltip.Content className="flex items-center gap-2">
        {label}
        {k && (
          <Kbd>
            <Kbd.Content>{k}</Kbd.Content>
          </Kbd>
        )}
      </Tooltip.Content>
    </Tooltip>
  );
}

const HOVER = "(hover: hover)";
const canHover = {
  subscribe(onChange: () => void) {
    const q = window.matchMedia(HOVER);
    q.addEventListener("change", onChange);
    return () => q.removeEventListener("change", onChange);
  },
  now: () => window.matchMedia(HOVER).matches,
};

// A tooltip on something that isn't a button (a chip, an icon), reachable by keyboard through Tooltip.Trigger.
// A touch screen has no hover, so there the same text opens with a tap, in a popover.
export function Hover({ tip, label, children }: { tip: ReactNode; label: string; children: ReactNode }) {
  const hover = useSyncExternalStore(canHover.subscribe, canHover.now, () => true);
  if (!hover)
    return (
      <Popover>
        <Popover.Trigger aria-label={label} className="inline-flex rounded-full">
          {children}
        </Popover.Trigger>
        <Popover.Content className="max-w-xs">
          <Popover.Dialog className="p-2.5 text-sm break-normal">{tip}</Popover.Dialog>
        </Popover.Content>
      </Popover>
    );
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

// A slot's chips, explained on hover: the listing's first photo, and a slot no approved room fitted well ("gap").
export function SlotChips({ r, chipClass }: { r: RenderView; chipClass?: string }) {
  return (
    <>
      {r.lead && (
        <Hover label="First photo" tip="The listing's first photo. Its Etsy crop is always 4:3.">
          <Chip size="sm" variant="soft" className={chipClass}>
            First photo
          </Chip>
        </Hover>
      )}
      {r.gap && (
        <Hover label="Next best" tip={`No approved room fitted “${r.label}” well, so this is the next best room.`}>
          <Chip size="sm" variant="soft" color="warning" className={chipClass}>
            Next best
          </Chip>
        </Hover>
      )}
      {r.enlarged && (
        <Hover
          label="Soft"
          tip={`The design is stretched ${r.enlarged}× in this image, so it may look soft. Zoom to 100% to check.`}
        >
          <Chip size="sm" variant="soft" color="warning" className={chipClass}>
            Soft
          </Chip>
        </Hover>
      )}
    </>
  );
}

// A clip path covering everything but the box, so the parts left out are dimmed.
export function hole(left: number, top: number, w: number, h: number): string {
  const p = (v: number) => `${(v * 100).toFixed(2)}%`;
  const [l, t, r, b] = [p(left), p(top), p(left + w), p(top + h)];
  return `polygon(0 0, 100% 0, 100% 100%, 0 100%, 0 0, ${l} ${t}, ${l} ${b}, ${r} ${b}, ${r} ${t}, ${l} ${t})`;
}

// A crop box (shares of the photo) as shares of the slot's frame (the whole photo, or a close-up).
export function inFrame(box: Box, frame: Box): Box {
  const [fx, fy, fw, fh] = frame;
  return [(box[0] - fx) / fw, (box[1] - fy) / fh, box[2] / fw, box[3] / fh];
}

export function ToolDialog({
  productId,
  r,
  tool,
  onClose,
}: {
  productId: number;
  r: RenderView;
  tool: ToolName;
  onClose: () => void;
}) {
  const { pending, error, run } = useAction();
  return (
    <Modal.Backdrop isOpen onOpenChange={(open) => !open && onClose()}>
      <Modal.Container size={tool === "crops" || tool === "move" ? "lg" : "md"}>
        <Modal.Dialog className={tool === "crops" ? "sm:max-w-5xl" : undefined}>
          <Modal.CloseTrigger />
          <Modal.Header>
            <Modal.Heading>
              {tool === "swap" && `Swap slot ${r.slot}: ${r.label}`}
              {tool === "move" && `Move the mural: slot ${r.slot}`}
              {tool === "scale" && `Pattern scale: slot ${r.slot}`}
              {tool === "crops" && `Crops: slot ${r.slot}`}
            </Modal.Heading>
          </Modal.Header>
          <Modal.Body>
            {tool === "swap" && (
              <SwapList r={r} pending={pending} onPick={(id) => run(() => swap(r.id, id), onClose)} />
            )}
            {tool === "move" && <MovePanel productId={productId} r={r} pending={pending} run={run} />}
            {tool === "scale" && (
              <ScalePanel r={r} pending={pending} onApply={(v) => run(() => setRepeat(r.id, v), onClose)} />
            )}
            {tool === "crops" && <CropsPanel productId={productId} r={r} pending={pending} run={run} />}
            {error && <p className="text-sm text-danger">{error}</p>}
          </Modal.Body>
        </Modal.Dialog>
      </Modal.Container>
    </Modal.Backdrop>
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
  const [bx, by, w, h] = inFrame(box, frame);
  const [pos, setPos] = useState<[number, number] | null>(null);
  const drag = useRef<{ px: number; py: number; left: number; top: number; width: number; height: number } | null>(
    null,
  );
  const left = pos ? pos[0] : bx;
  const top = pos ? pos[1] : by;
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
