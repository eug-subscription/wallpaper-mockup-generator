"use client";
import { Minus, Plus } from "@gravity-ui/icons";
import { Button, Kbd, Label, NumberField, Slider, ToggleButton, ToggleButtonGroup, Tooltip } from "@heroui/react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type ReactNode, useCallback, useEffect, useRef, useState, useTransition } from "react";
import { inchesText, issueLabel } from "@/lib/issues";
import { settle } from "@/lib/settle";
import { useTab } from "@/lib/tab";
import { fileUrl, type FixInput, type MockupDetail, type Stroke } from "@/lib/types";
import { numberOr } from "@/lib/units";
import { saveFix } from "../../actions";

type Tool = "corners" | "add" | "remove" | "wall";
type Pt = [number, number];
type Box = { left: number; top: number; width: number; height: number };
type View = { s: number; x: number; y: number }; // zoom over the fitted size; offset of the photo's centre, px

const TINT = "rgb(236, 0, 140)"; // the wallpaper area
const ERASE = "rgb(0, 190, 255)"; // remove strokes, when the mask is hidden
const BY_COLOUR = "rgb(255, 196, 0)"; // "wall colour only" strokes: decided by colour when saved
const CORNER_ISSUES = new Set([
  "geometry_implausible",
  "scale_unknown",
  "low_line_support",
  "scale_uncertain",
  "wall_too_tall",
]);
const CORNER_NAMES = ["top left", "top right", "bottom right", "bottom left"];
const DEFAULT_CORNERS: Pt[] = [
  [0.1, 0.1],
  [0.9, 0.1],
  [0.9, 0.9],
  [0.1, 0.9],
];
const HINT: Record<Tool, string> = {
  corners: "Drag each corner to where the wall meets the ceiling (top) and the floor (bottom), even outside the photo: zoom out for more room.",
  add: "Paint over wall that should get wallpaper.",
  remove: "Paint over anything that shouldn't get wallpaper.",
  wall: "Paint over a lamp, plant or other fine object, with some wall round it: when saved, the wall between its parts (and its shadow) gets paper and the object doesn't.",
};

const FIT: View = { s: 1, x: 0, y: 0 };
const MAX_ZOOM = 8;
const STEP = 1.5;
const MARGIN = 24; // room round the fitted photo
const OUTSIDE = 0.5; // a corner can be this far outside the photo, as a share of it (engine/prep/fix.py validate)

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
const typing = (e: KeyboardEvent) => (e.target as HTMLElement).closest("input, textarea, [contenteditable]") !== null;

// An icon button named by its tooltip, with its key.
function ZoomTool({ label, k, onPress, isDisabled, children }: {
  label: string;
  k: string;
  onPress: () => void;
  isDisabled?: boolean;
  children: ReactNode;
}) {
  return (
    <Tooltip>
      <Button isIconOnly size="sm" variant="ghost" aria-label={label} isDisabled={isDisabled} onPress={onPress}>
        {children}
      </Button>
      <Tooltip.Content className="flex items-center gap-2">
        {label}
        <Kbd>
          <Kbd.Content>{k}</Kbd.Content>
        </Kbd>
      </Tooltip.Content>
    </Tooltip>
  );
}

// `back`: the mockup's page, with the library list it was opened from.
export function Fixer({ m, back }: { m: MockupDetail; back: string }) {
  const router = useRouter();
  const tab = useTab();
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [tool, setTool] = useState<Tool>(m.issues.some((i) => CORNER_ISSUES.has(i)) ? "corners" : "add");
  const [radius, setRadius] = useState(1.5); // % of the long side
  const [strokes, setStrokes] = useState<Stroke[]>([]);
  const [corners, setCorners] = useState<Pt[]>(m.corners ?? DEFAULT_CORNERS);
  const [cornersMoved, setCornersMoved] = useState(false);
  const initialCeiling = Math.round(m.ceiling_in ?? 96);
  const [ceiling, setCeiling] = useState(initialCeiling);
  const [showMask, setShowMask] = useState(true);
  const [line, setLine] = useState(false); // straight strokes: press at one end, release at the other
  const [cursor, setCursor] = useState<Pt | null>(null);
  const [moved, setMoved] = useState<View | null>(null); // zoomed or moved by hand; null: fitted to the stage
  const [framed, setFramed] = useState(corners); // the corners the fitted view shows: not live, or it'd move mid-drag
  const [stage, setStage] = useState<{ w: number; h: number } | null>(null);
  const [aspect, setAspect] = useState(m.plate_size ? m.plate_size[0] / m.plate_size[1] : 4 / 3);
  const [space, setSpace] = useState(false); // held: drag to move around

  const stageRef = useRef<HTMLDivElement>(null);
  const imgBoxRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const maskLayer = useRef<HTMLCanvasElement | null>(null); // the stored mask, tinted, at preview size
  const drawing = useRef<Stroke | null>(null);
  const straight = useRef(false); // the stroke being drawn is a straight line
  const dragging = useRef<number | null>(null);
  const pointers = useRef(new Map<number, { x: number; y: number }>());
  const panning = useRef(false);

  const redraw = useCallback(() => {
    const canvas = canvasRef.current;
    const base = maskLayer.current;
    if (!canvas || !base) return;
    const { width: w, height: h } = canvas;
    const layer = document.createElement("canvas");
    layer.width = w;
    layer.height = h;
    const lctx = layer.getContext("2d")!;
    if (showMask) lctx.drawImage(base, 0, 0);
    const all = drawing.current ? [...strokes, drawing.current] : strokes;
    for (const s of all) {
      const r = s.r * Math.max(w, h);
      lctx.globalCompositeOperation = s.mode === "remove" && showMask ? "destination-out" : "source-over";
      lctx.strokeStyle = lctx.fillStyle = s.mode === "add" ? TINT : s.mode === "wall" ? BY_COLOUR : ERASE;
      lctx.lineWidth = 2 * r;
      lctx.lineCap = lctx.lineJoin = "round";
      lctx.beginPath();
      s.points.forEach(([x, y], i) => (i ? lctx.lineTo(x * w, y * h) : lctx.moveTo(x * w, y * h)));
      if (s.points.length === 1) {
        lctx.arc(s.points[0][0] * w, s.points[0][1] * h, r, 0, 2 * Math.PI);
        lctx.fill();
      } else lctx.stroke();
    }
    const ctx = canvas.getContext("2d")!;
    ctx.clearRect(0, 0, w, h);
    ctx.globalAlpha = 0.5;
    ctx.drawImage(layer, 0, 0);
  }, [strokes, showMask]);

  useEffect(redraw, [redraw]);

  // the stored mask as a tinted layer
  useEffect(() => {
    const img = new Image();
    img.onload = () => {
      const c = document.createElement("canvas");
      c.width = img.naturalWidth;
      c.height = img.naturalHeight;
      const ctx = c.getContext("2d")!;
      ctx.drawImage(img, 0, 0);
      const data = ctx.getImageData(0, 0, c.width, c.height);
      const px = data.data;
      for (let i = 0; i < px.length; i += 4) {
        const a = px[i]; // grey mask: alpha × 255
        px[i] = 236;
        px[i + 1] = 0;
        px[i + 2] = 140;
        px[i + 3] = a;
      }
      ctx.putImageData(data, 0, 0);
      maskLayer.current = c;
      const canvas = canvasRef.current;
      if (canvas) {
        canvas.width = c.width;
        canvas.height = c.height;
      }
      redraw();
    };
    img.src = fileUrl(m, "preview_mask.png");
    // eslint-disable-next-line react-hooks/exhaustive-deps -- load once per mockup version
  }, [m.id, m.prepared_at]);

  // the stage's size, to fit the photo in it
  useEffect(() => {
    const el = stageRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setStage({ w: el.clientWidth, h: el.clientHeight }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // the photo as large as fits the stage, then zoomed and moved; `box` is where it sits, for the overlay
  const fit = stage && {
    w: Math.min(stage.w - 2 * MARGIN, (stage.h - 2 * MARGIN) * aspect),
    h: Math.min(stage.h - 2 * MARGIN, (stage.w - 2 * MARGIN) / aspect),
  };
  // What the view can reach, as shares of the photo: the photo itself, and in Corners the room round it, where the
  // corners of a wall that goes out of the frame are.
  const span = (i: 0 | 1, of: Pt[], room: number): Pt => {
    const at = tool === "corners" ? of.map((c) => c[i]) : [];
    return [Math.min(-room, ...at), Math.max(1 + room, ...at)];
  };
  // the photo with every corner in sight
  const fitted = (): View => {
    if (!stage || !fit || tool !== "corners") return FIT;
    const [x0, x1] = span(0, framed, 0);
    const [y0, y1] = span(1, framed, 0);
    const s = Math.min(1, (stage.w - 2 * MARGIN) / (fit.w * (x1 - x0)), (stage.h - 2 * MARGIN) / (fit.h * (y1 - y0)));
    return { s, x: ((1 - x0 - x1) / 2) * fit.w * s, y: ((1 - y0 - y1) / 2) * fit.h * s };
  };
  const minZoom = tool === "corners" ? Math.min(1 / (1 + 2 * OUTSIDE), fitted().s) : 1;
  const clampView = ({ s, x, y }: View): View => {
    if (!stage || !fit) return FIT;
    const t = clamp(s, minZoom, MAX_ZOOM);
    // larger than the stage, it moves only as far as its edges (and the margin); smaller, it stays centred
    const lim = (v: number, img: number, room: number, [from, to]: Pt) => {
      const lo = room / 2 - MARGIN - (to - 0.5) * img;
      const hi = MARGIN - room / 2 + (0.5 - from) * img;
      return lo < hi ? clamp(v, lo, hi) : (lo + hi) / 2;
    };
    const room = tool === "corners" ? OUTSIDE : 0;
    return {
      s: t,
      x: lim(x, fit.w * t, stage.w, span(0, corners, room)),
      y: lim(y, fit.h * t, stage.h, span(1, corners, room)),
    };
  };
  const view = clampView(moved ?? fitted());
  const box: Box | null =
    stage && fit
      ? {
          left: stage.w / 2 + view.x - (fit.w * view.s) / 2,
          top: stage.h / 2 + view.y - (fit.h * view.s) / 2,
          width: fit.w * view.s,
          height: fit.h * view.s,
        }
      : null;
  const move = (f: (v: View) => View) => setMoved((c) => clampView(f(clampView(c ?? fitted()))));
  const refit = () => {
    setMoved(null);
    setFramed(corners);
  };
  // zoom to f(zoom), keeping the point (px, py) from the stage's centre where it is
  const zoom = (f: (s: number) => number, px = 0, py = 0) =>
    move((c) => {
      const t = clamp(f(c.s), minZoom, MAX_ZOOM);
      return { s: t, x: px - (px - c.x) * (t / c.s), y: py - (py - c.y) * (t / c.s) };
    });
  const fromCentre = (clientX: number, clientY: number): [number, number] => {
    const b = stageRef.current!.getBoundingClientRect();
    return [clientX - b.left - b.width / 2, clientY - b.top - b.height / 2];
  };

  // the wheel (or a trackpad pinch) zooms the photo, not the page (a passive listener can't prevent scrolling)
  useEffect(() => {
    const el = stageRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const [px, py] = fromCentre(e.clientX, e.clientY);
      zoom((s) => s * Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.002)), px, py);
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  });

  // + − zoom, 0 fits, Space held moves around
  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      if (typing(e) || e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === " ") {
        e.preventDefault();
        setSpace(true);
      } else if (e.key === "+" || e.key === "=") zoom((s) => s * STEP);
      else if (e.key === "-") zoom((s) => s / STEP);
      else if (e.key === "0") refit();
    };
    const up = (e: KeyboardEvent) => e.key === " " && setSpace(false);
    window.addEventListener("keydown", down);
    window.addEventListener("keyup", up);
    return () => {
      window.removeEventListener("keydown", down);
      window.removeEventListener("keyup", up);
    };
  });

  const toImage = (e: React.PointerEvent): Pt => {
    const r = imgBoxRef.current!.getBoundingClientRect();
    return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height];
  };

  const inPhoto = (p: Pt): Pt => [clamp(p[0], -0.05, 1.05), clamp(p[1], -0.05, 1.05)];

  // One finger or the mouse paints (or, in Corners, with Space held or the middle button, moves the photo); a
  // second finger turns it into a pinch.
  const onPointerDown = (e: React.PointerEvent) => {
    stageRef.current!.setPointerCapture(e.pointerId);
    pointers.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (pointers.current.size > 1) {
      drawing.current = null;
      panning.current = true;
      redraw();
      return;
    }
    if (space || e.button === 1 || tool === "corners") {
      panning.current = true;
      return;
    }
    straight.current = line || e.shiftKey;
    drawing.current = { mode: tool, r: radius / 100, points: [inPhoto(toImage(e))] };
    redraw();
  };

  const onPointerMove = (e: React.PointerEvent) => {
    const p = toImage(e);
    setCursor(p);
    if (dragging.current !== null) {
      const i = dragging.current;
      setCorners((cs) => cs.map((c, j) => (j === i ? [clamp(p[0], -OUTSIDE, 1 + OUTSIDE), clamp(p[1], -OUTSIDE, 1 + OUTSIDE)] : c)));
      setCornersMoved(true);
      return;
    }
    const ps = pointers.current;
    const last = ps.get(e.pointerId);
    if (last) ps.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (panning.current && last) {
      if (ps.size === 1) move((c) => ({ ...c, x: c.x + e.clientX - last.x, y: c.y + e.clientY - last.y }));
      else {
        // pinch: the change in distance between the two fingers, about their midpoint
        const other = [...ps.entries()].find(([pid]) => pid !== e.pointerId)![1];
        const d0 = Math.hypot(last.x - other.x, last.y - other.y);
        const d1 = Math.hypot(e.clientX - other.x, e.clientY - other.y);
        const [px, py] = fromCentre((e.clientX + other.x) / 2, (e.clientY + other.y) / 2);
        if (d0 > 0) zoom((s) => (s * d1) / d0, px, py);
      }
      return;
    }
    const s = drawing.current;
    if (!s || !box) return;
    if (straight.current) {
      s.points = [s.points[0], inPhoto(p)];
      redraw();
      return;
    }
    const prev = s.points[s.points.length - 1];
    const long = Math.max(box.width, box.height);
    const dist = Math.hypot((p[0] - prev[0]) * box.width, (p[1] - prev[1]) * box.height);
    if (dist > (s.r * long) / 3) {
      s.points.push(inPhoto(p));
      redraw();
    }
  };

  const onPointerUp = (e: React.PointerEvent) => {
    pointers.current.delete(e.pointerId);
    if (pointers.current.size === 0) panning.current = false;
    dragging.current = null;
    const s = drawing.current;
    drawing.current = null;
    if (s && e.type === "pointerup") setStrokes((all) => [...all, s]);
    else if (s) redraw(); // cancelled: dropped
  };

  const fix: FixInput = {};
  if (strokes.length) fix.strokes = strokes;
  if (cornersMoved) fix.corners = corners;
  if (ceiling !== initialCeiling) fix.ceiling_in = ceiling;
  const changed = Object.keys(fix).length > 0;

  const save = () =>
    start(async () => {
      const r = await settle(saveFix(tab, m.id, fix));
      if (r.ok) router.push(back);
      else setError(r.error);
    });

  const pos = (p: Pt) => (box ? { x: box.left + p[0] * box.width, y: box.top + p[1] * box.height } : { x: 0, y: 0 });
  const brushPx = box ? (radius / 100) * Math.max(box.width, box.height) : 0;

  return (
    <main className="mx-auto flex max-w-7xl flex-col gap-4 p-6">
      <div className="flex flex-col gap-1">
        <Link href={back} className="text-sm text-accent">
          ← Back without saving
        </Link>
        <h1 className="text-xl font-semibold break-all">Fix: {m.name}</h1>
        {m.issues.length > 0 && <p className="text-sm text-muted">Issues: {m.issues.map(issueLabel).join(" · ")}</p>}
      </div>

      <div className="flex flex-wrap items-end gap-4">
        <ToggleButtonGroup
          selectionMode="single"
          disallowEmptySelection
          selectedKeys={[tool]}
          onSelectionChange={(keys) => {
            setTool([...keys][0] as Tool);
            setFramed(corners);
          }}
        >
          <ToggleButton id="add">Brush wall in</ToggleButton>
          <ToggleButton id="remove">
            <ToggleButtonGroup.Separator />
            Brush wall out
          </ToggleButton>
          <ToggleButton id="wall">
            <ToggleButtonGroup.Separator />
            Wall colour only
          </ToggleButton>
          <ToggleButton id="corners">
            <ToggleButtonGroup.Separator />
            Corners
          </ToggleButton>
        </ToggleButtonGroup>
        <ToggleButtonGroup
          size="sm"
          aria-label="Stroke shape"
          selectionMode="single"
          disallowEmptySelection
          selectedKeys={[line ? "line" : "free"]}
          onSelectionChange={(keys) => setLine([...keys][0] === "line")}
          isDisabled={tool === "corners"}
        >
          <ToggleButton id="free">Freehand</ToggleButton>
          <ToggleButton id="line">
            <ToggleButtonGroup.Separator />
            Straight
          </ToggleButton>
        </ToggleButtonGroup>
        <Slider
          className="w-48"
          minValue={0.3}
          maxValue={8}
          step={0.1}
          value={radius}
          onChange={(v) => setRadius(v as number)}
          isDisabled={tool === "corners"}
        >
          <Label className="text-xs">Brush size (% of the photo)</Label>
          <Slider.Output className="text-xs" />
          <Slider.Track>
            <Slider.Fill />
            <Slider.Thumb />
          </Slider.Track>
        </Slider>
        <NumberField
          className="w-36"
          minValue={60}
          maxValue={300}
          value={ceiling}
          onChange={(v) => setCeiling(Math.round(numberOr(v, initialCeiling)))}
        >
          <Label className="text-xs">Ceiling height (in)</Label>
          <NumberField.Group>
            <NumberField.DecrementButton />
            <NumberField.Input />
            <NumberField.IncrementButton />
          </NumberField.Group>
        </NumberField>
        <span className="pb-2 text-sm text-muted">{inchesText(ceiling)}. Not sure? Leave it.</span>
      </div>
      <p className="text-sm text-muted">
        {HINT[tool]}
        {tool !== "corners" &&
          (line ? " Press at one end and drag to the other." : " Hold Shift for a straight line.")}{" "}
        Scroll or pinch to zoom; drag with Space held, or with two fingers, to move around.
      </p>

      {/* sized to the window, so the whole photo and the buttons below fit on screen */}
      <div
        ref={stageRef}
        className={`relative h-[max(24rem,calc(100dvh-23rem))] touch-none overflow-hidden bg-surface-secondary ${
          space || tool === "corners" ? "cursor-grab active:cursor-grabbing" : "cursor-none"
        } select-none`}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        onPointerLeave={() => setCursor(null)}
      >
        {/* always there (no size until the stage is measured), so the mask's canvas is ready when it loads */}
        <div
          ref={imgBoxRef}
          className="absolute top-1/2 left-1/2"
          style={{
            width: fit?.w ?? 0,
            height: fit?.h ?? 0,
            transform: `translate(-50%, -50%) translate(${view.x}px, ${view.y}px) scale(${view.s})`,
          }}
        >
          {/* eslint-disable-next-line @next/next/no-img-element -- served by our own proxy, already sized */}
          <img
            src={fileUrl(m, "preview_plate.jpg")}
            alt=""
            className="block size-full"
            draggable={false}
            onLoad={(e) => setAspect(e.currentTarget.naturalWidth / e.currentTarget.naturalHeight)}
          />
          <canvas ref={canvasRef} className="pointer-events-none absolute inset-0 h-full w-full" />
        </div>
        {box && (
          <svg className="pointer-events-none absolute inset-0 h-full w-full overflow-visible">
            <polygon
              points={corners.map((c) => `${pos(c).x},${pos(c).y}`).join(" ")}
              fill="none"
              stroke="white"
              strokeWidth={tool === "corners" ? 2 : 1}
              strokeDasharray={tool === "corners" ? undefined : "6 4"}
              opacity={tool === "corners" ? 1 : 0.6}
            />
            {tool === "corners" &&
              corners.map((c, i) => (
                <circle
                  key={i}
                  cx={pos(c).x}
                  cy={pos(c).y}
                  r={10}
                  fill="white"
                  stroke="black"
                  strokeWidth={2}
                  className="pointer-events-auto cursor-grab"
                  aria-label={`Wall corner, ${CORNER_NAMES[i]}`}
                  onPointerDown={(e) => {
                    e.stopPropagation();
                    stageRef.current?.setPointerCapture(e.pointerId);
                    dragging.current = i;
                  }}
                />
              ))}
            {tool !== "corners" && cursor && !space && (
              <circle
                cx={pos(cursor).x}
                cy={pos(cursor).y}
                r={brushPx}
                fill="none"
                stroke={tool === "add" ? TINT : tool === "wall" ? BY_COLOUR : ERASE}
                strokeWidth={2}
              />
            )}
          </svg>
        )}
        <div
          className="absolute right-3 bottom-3 flex cursor-auto items-center gap-1 rounded-full bg-surface p-1 shadow"
          onPointerDown={(e) => e.stopPropagation()}
          onPointerMove={(e) => e.stopPropagation()}
          onPointerEnter={() => setCursor(null)}
        >
          <ToggleButton isSelected={showMask} onChange={setShowMask} size="sm" className="me-1">
            {showMask ? "Hide mask" : "Show mask"}
          </ToggleButton>
          <ZoomTool label="Zoom out" k="−" isDisabled={view.s <= minZoom} onPress={() => zoom((s) => s / STEP)}>
            <Minus />
          </ZoomTool>
          <span className="w-10 text-center text-sm tabular-nums">{view.s.toFixed(1)}×</span>
          <ZoomTool label="Zoom in" k="+" isDisabled={view.s >= MAX_ZOOM} onPress={() => zoom((s) => s * STEP)}>
            <Plus />
          </ZoomTool>
          <Tooltip>
            <Button size="sm" variant="ghost" isDisabled={!moved && framed === corners} onPress={refit}>
              Fit
            </Button>
            <Tooltip.Content className="flex items-center gap-2">
              Fit to screen
              <Kbd>
                <Kbd.Content>0</Kbd.Content>
              </Kbd>
            </Tooltip.Content>
          </Tooltip>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <Button isDisabled={!changed} isPending={pending} onPress={save}>
          Save and re-prepare
        </Button>
        <Button variant="outline" isDisabled={!strokes.length} onPress={() => setStrokes((s) => s.slice(0, -1))}>
          Undo stroke
        </Button>
        <Button variant="ghost" isDisabled={!strokes.length} onPress={() => setStrokes([])}>
          Clear strokes
        </Button>
        <Button
          variant="ghost"
          isDisabled={!cornersMoved}
          onPress={() => {
            setCorners(m.corners ?? DEFAULT_CORNERS);
            setFramed(m.corners ?? DEFAULT_CORNERS);
            setCornersMoved(false);
          }}
        >
          Reset corners
        </Button>
        <span className="text-sm text-muted">
          Re-preparing takes about half a minute and costs nothing: the AI results are cached.
        </span>
        {error && <p className="text-sm text-danger">{error}</p>}
      </div>
    </main>
  );
}
