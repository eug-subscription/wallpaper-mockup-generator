"use client";
// A slot's tools (swap, move or scale): dialogs from its card, the same panels in popovers in the image viewer, and the
// helpers both use.
import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp } from "@gravity-ui/icons";
import { Segment } from "@heroui-pro/react";
import { Button, Chip, Kbd, Label, Modal, NumberField, Popover, Tooltip } from "@heroui/react";
import { useRouter } from "next/navigation";
import { type ComponentProps, type ReactNode, useState, useSyncExternalStore, useTransition } from "react";
import { DECISION_COLOR, roomLabel } from "@/lib/product-display";
import { previewUrl, type ActionResult, type Box, type RenderView } from "@/lib/types";
import { inCm } from "@/lib/units";
import { moveMural, setRepeat, swap } from "../actions";

export type ToolName = "swap" | "move" | "scale";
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

// A slot's chips, explained on hover: the listing's first photo, and a slot no approved room fitted well ("gap"),
// with how many rooms there were to choose from (`pool`).
export function SlotChips({ r, chipClass, pool }: { r: RenderView; chipClass?: string; pool?: string }) {
  return (
    <>
      {r.lead && (
        <Hover label="First photo" tip="The listing's first photo. Its Etsy frame is always 4:3.">
          <Chip size="sm" variant="soft" className={chipClass}>
            First photo
          </Chip>
        </Hover>
      )}
      {r.gap && (
        <Hover
          label="Next best"
          tip={`No approved room fitted “${r.label}” well, so this is the next best ${pool ? `of the ${pool}` : "room"}.`}
        >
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

// A slot's decision where it can't change: "Saved" for an image in Drive (its files on hover), else Approved or Rejected.
export function DecisionChip({ r }: { r: RenderView }) {
  if (r.saved) {
    const { etsy, shopify } = r.exports;
    const file = (e: RenderView["exports"][string]) => `${e.width} × ${e.height}, ${(e.bytes / 2 ** 20).toFixed(1)} MB`;
    const tip = (
      <span className="flex flex-col gap-1">
        <span>In Drive as {(etsy ?? shopify)?.name}. A saved image can&apos;t change.</span>
        <span className="tabular-nums">
          {[etsy && `Etsy ${file(etsy)}`, shopify && `Shopify ${file(shopify)}`].filter(Boolean).join(" · ")}
        </span>
      </span>
    );
    return (
      <Hover label="Saved" tip={tip}>
        <Chip size="sm" variant="soft" color="success">
          Saved
        </Chip>
      </Hover>
    );
  }
  return (
    <Chip size="sm" variant="soft" color={DECISION_COLOR[r.decision]}>
      {r.decision === "approved" ? "Approved" : "Rejected"}
    </Chip>
  );
}

// A clip path covering everything but the box, so the parts left out are dimmed.
export function hole(left: number, top: number, w: number, h: number): string {
  const p = (v: number) => `${(v * 100).toFixed(2)}%`;
  const [l, t, r, b] = [p(left), p(top), p(left + w), p(top + h)];
  return `polygon(0 0, 100% 0, 100% 100%, 0 100%, 0 0, ${l} ${t}, ${l} ${b}, ${r} ${b}, ${r} ${t}, ${l} ${t})`;
}

// An export's box (shares of the photo) as shares of the slot's frame (the whole photo, or a close-up).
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
      <Modal.Container size={tool === "move" ? "lg" : "md"}>
        <Modal.Dialog>
          <Modal.CloseTrigger />
          <Modal.Header>
            <Modal.Heading>
              {tool === "swap" && `Swap slot ${r.slot}: ${r.label}`}
              {tool === "move" && `Move the mural: slot ${r.slot}`}
              {tool === "scale" && `Pattern scale: slot ${r.slot}`}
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
            {error && <p className="text-sm text-danger">{error}</p>}
          </Modal.Body>
        </Modal.Dialog>
      </Modal.Container>
    </Modal.Backdrop>
  );
}

export function SwapList({ r, pending, onPick }: { r: RenderView; pending: boolean; onPick: (id: number) => void }) {
  const n = r.alternatives.length;
  const best = n === 1 ? "The only room" : `The best ${n} rooms`;
  const order = n === 1 ? "" : ", best first";
  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-muted">
        {/* what it's chosen from, so it squares with the "Next best" tip's count of all the folder's rooms */}
        {r.crop
          ? `${best} for a close-up${order}. A close-up can show a room another slot uses.`
          : `${best} for this slot that no other slot uses${order}.`}{" "}
        The new room renders in a few seconds.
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
            <span className="mx-3 mb-3 line-clamp-2 text-xs text-muted">{a.summary}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

function MovePanel({ productId, r, pending, run }: { productId: number; r: RenderView; pending: boolean; run: Run }) {
  return (
    <div className="flex flex-col gap-4">
      <div className="relative overflow-hidden rounded-xl bg-surface-secondary">
        {r.preview && (
          // eslint-disable-next-line @next/next/no-img-element -- served by our own proxy
          <img src={previewUrl(productId, r.preview)} alt="" className="max-h-[55vh] w-full object-contain" />
        )}
        {BUSY.has(r.status) && <div className="halftone" />}
      </div>
      <MoveControls r={r} pending={pending} run={run} />
    </div>
  );
}

export function MoveControls({ r, pending, run }: { r: RenderView; pending: boolean; run: Run }) {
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

export function ScalePanel({ r, pending, onApply }: { r: RenderView; pending: boolean; onApply: (v: number) => void }) {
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
