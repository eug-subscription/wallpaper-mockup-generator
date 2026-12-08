"use client";
import { Button, Label, NumberField, Slider, ToggleButton, ToggleButtonGroup } from "@heroui/react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, useTransition } from "react";
import { inchesText, issueLabel } from "@/lib/issues";
import { fileUrl, type FixInput, type MockupDetail, type Stroke } from "@/lib/types";
import { saveFix } from "../../actions";

type Tool = "corners" | "add" | "remove" | "wall";
type Pt = [number, number];
type Box = { left: number; top: number; width: number; height: number };

const TINT = "rgb(236, 0, 140)"; // the wallpaper area
const ERASE = "rgb(0, 190, 255)"; // remove strokes, when the mask is hidden
const BY_COLOUR = "rgb(255, 196, 0)"; // "wall colour only" strokes: decided by colour when saved
const CORNER_ISSUES = new Set(["geometry_implausible", "scale_unknown", "low_line_support", "scale_uncertain"]);
const CORNER_NAMES = ["top left", "top right", "bottom right", "bottom left"];
const DEFAULT_CORNERS: Pt[] = [
  [0.1, 0.1],
  [0.9, 0.1],
  [0.9, 0.9],
  [0.1, 0.9],
];
const HINT: Record<Tool, string> = {
  corners: "Drag each corner to where the wall meets the ceiling (top) and the floor (bottom), even outside the photo.",
  add: "Paint over wall that should get wallpaper.",
  remove: "Paint over anything that shouldn't get wallpaper.",
  wall: "Paint over a lamp, plant or other fine object, with some wall round it: when saved, the wall between its parts (and its shadow) gets paper and the object doesn't.",
};

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

export function Fixer({ m }: { m: MockupDetail }) {
  const router = useRouter();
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
  const [box, setBox] = useState<Box | null>(null);
  const [cursor, setCursor] = useState<Pt | null>(null);

  const stageRef = useRef<HTMLDivElement>(null);
  const imgBoxRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const maskLayer = useRef<HTMLCanvasElement | null>(null); // the stored mask, tinted, at preview size
  const drawing = useRef<Stroke | null>(null);
  const dragging = useRef<number | null>(null);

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

  // where the image sits inside the stage, for the corner overlay
  useEffect(() => {
    const el = imgBoxRef.current;
    if (!el) return;
    const measure = () =>
      setBox({ left: el.offsetLeft, top: el.offsetTop, width: el.offsetWidth, height: el.offsetHeight });
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    measure();
    return () => ro.disconnect();
  }, []);

  const toImage = (e: React.PointerEvent): Pt => {
    const r = imgBoxRef.current!.getBoundingClientRect();
    return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height];
  };

  const onPointerDown = (e: React.PointerEvent) => {
    if (tool === "corners") return;
    (e.target as Element).setPointerCapture(e.pointerId);
    const [x, y] = toImage(e);
    drawing.current = { mode: tool, r: radius / 100, points: [[clamp(x, -0.05, 1.05), clamp(y, -0.05, 1.05)]] };
    redraw();
  };

  const onPointerMove = (e: React.PointerEvent) => {
    const p = toImage(e);
    setCursor(p);
    if (dragging.current !== null) {
      const i = dragging.current;
      setCorners((cs) => cs.map((c, j) => (j === i ? [clamp(p[0], -0.4, 1.4), clamp(p[1], -0.4, 1.4)] : c)));
      setCornersMoved(true);
      return;
    }
    const s = drawing.current;
    if (!s || !box) return;
    const last = s.points[s.points.length - 1];
    const long = Math.max(box.width, box.height);
    const dist = Math.hypot((p[0] - last[0]) * box.width, (p[1] - last[1]) * box.height);
    if (dist > (s.r * long) / 3) {
      s.points.push([clamp(p[0], -0.05, 1.05), clamp(p[1], -0.05, 1.05)]);
      redraw();
    }
  };

  const onPointerUp = () => {
    dragging.current = null;
    const s = drawing.current;
    drawing.current = null;
    if (s) setStrokes((all) => [...all, s]);
  };

  const fix: FixInput = {};
  if (strokes.length) fix.strokes = strokes;
  if (cornersMoved) fix.corners = corners;
  if (ceiling !== initialCeiling) fix.ceiling_in = ceiling;
  const changed = Object.keys(fix).length > 0;

  const save = () =>
    start(async () => {
      const r = await saveFix(m.id, fix);
      if (r.ok) router.push(`/library/${m.id}`);
      else setError(r.error);
    });

  const pos = (p: Pt) => (box ? { x: box.left + p[0] * box.width, y: box.top + p[1] * box.height } : { x: 0, y: 0 });
  const brushPx = box ? (radius / 100) * Math.max(box.width, box.height) : 0;

  return (
    <main className="mx-auto flex max-w-7xl flex-col gap-4 p-6">
      <div className="flex flex-col gap-1">
        <Link href={`/library/${m.id}`} className="text-sm text-accent">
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
          onSelectionChange={(keys) => setTool([...keys][0] as Tool)}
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
          onChange={(v) => setCeiling(Math.round(v ?? initialCeiling))}
        >
          <Label className="text-xs">Ceiling height (in)</Label>
          <NumberField.Group>
            <NumberField.DecrementButton />
            <NumberField.Input />
            <NumberField.IncrementButton />
          </NumberField.Group>
        </NumberField>
        <span className="pb-2 text-sm text-muted">{inchesText(ceiling)}</span>
        <ToggleButton isSelected={showMask} onChange={setShowMask} size="sm">
          {showMask ? "Hide mask" : "Show mask"}
        </ToggleButton>
      </div>
      <p className="text-sm text-muted">{HINT[tool]}</p>

      <div
        ref={stageRef}
        className="relative touch-none bg-surface-secondary p-10 select-none"
        style={{ cursor: tool === "corners" ? "default" : "none" }}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerLeave={() => setCursor(null)}
      >
        <div ref={imgBoxRef} className="relative">
          {/* eslint-disable-next-line @next/next/no-img-element -- served by our own proxy, already sized */}
          <img src={fileUrl(m, "preview_plate.jpg")} alt="" className="block w-full" draggable={false} />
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
            {tool !== "corners" && cursor && (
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
