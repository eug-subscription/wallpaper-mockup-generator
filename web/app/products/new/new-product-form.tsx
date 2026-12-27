"use client";
import { ArrowRotateLeft, ArrowRotateRight, Picture } from "@gravity-ui/icons";
import { DropZone, Segment } from "@heroui-pro/react";
import { Alert, Button, Card, Description, Input, Label, NumberField, TextField, Tooltip } from "@heroui/react";
import { useRouter } from "next/navigation";
import { type ComponentProps, startTransition, useLayoutEffect, useRef, useState } from "react";
import { markStale, useTab } from "@/lib/tab";
import type { Failed } from "@/lib/types";
import { inCm, numberOr, resolutionWarning } from "@/lib/units";

type Kind = "pattern" | "mural";
type DropEvent = Parameters<NonNullable<ComponentProps<typeof DropZone.Area>["onDrop"]>>[0];

const TURNED_SIDE = 2048; // a turned preview's long side at most: sharp at 2x in the drop zone
// the API's limit (api/design_files.py MAX_BYTES), checked here first: a larger file was sent whole, cut short on
// the way, and answered with a parser error (codebase review W4)
const MAX_DESIGN_BYTES = 200 * 2 ** 20;
const TOO_BIG = "The design is over 200 MB, the largest file the app takes.";

// what a failed upload says when the answer has no message of its own
function uploadFailed(status: number): string {
  if (status === 401 || status === 403) return "You've been signed out. Reload the page to sign in, then upload again.";
  if (status === 413) return TOO_BIG;
  return `Upload failed (${status}).`;
}

function nameFrom(file: string): string {
  return file
    .replace(/\.[a-z]+$/i, "")
    .replace(/[_-]+/g, " ")
    .trim();
}

// The preview turned (degrees clockwise), for display only: the file is uploaded as it is, with the turn, and the
// API turns the design itself, pixel for pixel. A canvas, as a turned <img> would keep its unturned box.
function drawTurned(canvas: HTMLCanvasElement, img: HTMLImageElement, rotation: number) {
  const k = Math.min(1, TURNED_SIDE / Math.max(img.naturalWidth, img.naturalHeight));
  const w = Math.round(img.naturalWidth * k);
  const h = Math.round(img.naturalHeight * k);
  const sideways = rotation % 180 !== 0;
  canvas.width = sideways ? h : w; // also clears the canvas and its transform
  canvas.height = sideways ? w : h;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  ctx.translate(canvas.width / 2, canvas.height / 2);
  ctx.rotate((rotation * Math.PI) / 180);
  ctx.drawImage(img, -w / 2, -h / 2, w, h);
}

// Next keeps this page alive in the background (cacheComponents), state and all, so after an upload the form starts
// again empty: a new key, applied with the navigation so the old form doesn't flash empty first.
export function NewProductForm({ defaultRepeat }: { defaultRepeat: number }) {
  const [round, setRound] = useState(0);
  return <Form key={round} defaultRepeat={defaultRepeat} onUploaded={() => setRound((n) => n + 1)} />;
}

function Form({ defaultRepeat, onUploaded }: { defaultRepeat: number; onUploaded: () => void }) {
  const router = useRouter();
  const tab = useTab();
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [size, setSize] = useState<[number, number] | null>(null); // the file's own
  const [rotation, setRotation] = useState(0); // degrees clockwise, in quarter turns
  const [kind, setKind] = useState<Kind>("pattern");
  const [repeat, setRepeat] = useState(defaultRepeat); // Settings › Defaults
  const [sku, setSku] = useState("");
  const [name, setName] = useState("");
  // typed by the user, for the file shown or before there was one; otherwise the name follows the file
  const [ownName, setOwnName] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const source = useRef<HTMLImageElement | null>(null);
  const canvas = useRef<HTMLCanvasElement>(null);

  // before paint, so a turned preview never shows as an empty canvas first
  useLayoutEffect(() => {
    if (rotation && size && source.current && canvas.current) drawTurned(canvas.current, source.current, rotation);
  }, [rotation, size]);

  const choose = (f: File | undefined) => {
    if (!f) return;
    if (preview) URL.revokeObjectURL(preview);
    const url = URL.createObjectURL(f);
    const img = new Image();
    img.onload = () => setSize([img.naturalWidth, img.naturalHeight]);
    img.src = url;
    source.current = img;
    setFile(f);
    setPreview(url);
    setSize(null);
    setRotation(0);
    setError(f.size > MAX_DESIGN_BYTES ? TOO_BIG : null);
    // a name typed for the previous file doesn't belong to this one (owner, 10 Dec 2026)
    if (!ownName || file) {
      setName(nameFrom(f.name));
      setOwnName(false);
    }
  };

  const drop = async (e: DropEvent) => {
    const item = e.items.find((i) => i.kind === "file");
    if (item?.kind === "file") choose(await item.getFile());
  };

  const clear = () => {
    if (preview) URL.revokeObjectURL(preview);
    setFile(null);
    setPreview(null);
    setSize(null);
    setRotation(0);
    setError(null); // a file's "over 200 MB" went with it
    setOwnName(false); // the next file brings its own name
  };

  const turned: [number, number] | null = size && rotation % 180 ? [size[1], size[0]] : size; // as it will be used
  const warning = turned ? resolutionWarning(kind, turned, repeat) : null;
  const ready =
    file && file.size <= MAX_DESIGN_BYTES && sku.trim() && name.trim() && (kind === "mural" || repeat >= 2);

  const submit = async () => {
    if (!file) return;
    setSending(true);
    setError(null);
    const form = new FormData();
    form.set("file", file);
    form.set("kind", kind);
    form.set("sku", sku.trim());
    form.set("name", name.trim());
    if (kind === "pattern") form.set("repeat_in", String(repeat));
    if (rotation) form.set("rotation", String(rotation));
    try {
      const res = await fetch(`/api/products?w=${encodeURIComponent(tab)}`, { method: "POST", body: form });
      const body = (await res.json().catch(() => ({}))) as { id?: number } & Partial<Failed>;
      if (body.stale) markStale(); // another workspace is open now: refused, and the form stays as it is
      if (body.to) window.location.assign(body.to); // access has ended: to the sign-in page, which says why
      if (!res.ok || !body.id) throw new Error(body.error ?? uploadFailed(res.status));
      startTransition(() => {
        router.push(`/products/${body.id}`);
        onUploaded();
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed.");
      setSending(false);
    }
  };

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_24rem]">
      {/* A fixed height on wide screens, so the drop zone doesn't follow the card's height as Pattern/Mural changes it */}
      <DropZone className="min-w-0">
        <DropZone.Area onDrop={drop} className="min-h-80 lg:h-[32rem]">
          {preview ? (
            <div className="flex min-h-0 w-full flex-1 items-center justify-center">
              {rotation ? (
                <canvas
                  ref={canvas}
                  role="img"
                  aria-label={`Design preview, turned ${rotation}°`}
                  className="max-h-[28rem] max-w-full rounded-lg lg:max-h-full"
                />
              ) : (
                // eslint-disable-next-line @next/next/no-img-element -- a local object URL
                <img
                  src={preview}
                  alt="Design preview"
                  className="max-h-[28rem] max-w-full rounded-lg object-contain lg:max-h-full"
                />
              )}
            </div>
          ) : (
            <>
              <DropZone.Icon>
                <Picture />
              </DropZone.Icon>
              <DropZone.Label>Drop the design here</DropZone.Label>
              <DropZone.Description>
                JPG, PNG or WebP at full resolution, up to 200 MB. It&apos;s kept exactly as uploaded.
              </DropZone.Description>
            </>
          )}
          <div className="mt-1 flex items-center gap-2">
            <DropZone.Trigger className="mt-0">{file ? "Choose another" : "Choose file"}</DropZone.Trigger>
            {size && (
              <>
                <Tooltip>
                  <Button
                    isIconOnly
                    variant="outline"
                    aria-label="Rotate left"
                    onPress={() => setRotation((r) => (r + 270) % 360)}
                  >
                    <ArrowRotateLeft />
                  </Button>
                  <Tooltip.Content>Rotate left</Tooltip.Content>
                </Tooltip>
                <Tooltip>
                  <Button
                    isIconOnly
                    variant="outline"
                    aria-label="Rotate right"
                    onPress={() => setRotation((r) => (r + 90) % 360)}
                  >
                    <ArrowRotateRight />
                  </Button>
                  <Tooltip.Content>Rotate right</Tooltip.Content>
                </Tooltip>
              </>
            )}
          </div>
        </DropZone.Area>
        <DropZone.Input accept="image/jpeg,image/png,image/webp" onSelect={(files) => choose(files[0])} />
        {file && (
          <DropZone.FileList>
            <DropZone.FileItem>
              <DropZone.FileInfo>
                <DropZone.FileName>{file.name}</DropZone.FileName>
                <DropZone.FileMeta className="tabular-nums">
                  {turned ? `${turned[0]} × ${turned[1]} px` : "Reading…"} · {(file.size / 2 ** 20).toFixed(1)} MB
                </DropZone.FileMeta>
              </DropZone.FileInfo>
              <Tooltip>
                <DropZone.FileRemoveTrigger aria-label={`Remove ${file.name}`} onPress={clear} />
                <Tooltip.Content>Remove</Tooltip.Content>
              </Tooltip>
            </DropZone.FileItem>
          </DropZone.FileList>
        )}
      </DropZone>

      {/* fills the row, with the button pinned to the bottom, level with the drop zone */}
      <Card>
        <Card.Content className="flex flex-col gap-6">
          <div className="flex flex-col gap-2">
            <span id="kind-label" className="text-sm font-medium">
              Kind
            </span>
            <Segment
              aria-labelledby="kind-label"
              className="self-start"
              selectedKey={kind}
              onSelectionChange={(k) => setKind(k as Kind)}
            >
              <Segment.Item id="pattern">Pattern</Segment.Item>
              <Segment.Item id="mural">Mural</Segment.Item>
            </Segment>
          </div>

          {kind === "pattern" ? (
            <NumberField
              variant="secondary"
              minValue={2}
              maxValue={200}
              step={0.5}
              value={repeat}
              onChange={(v) => setRepeat(numberOr(v, defaultRepeat))}
            >
              <Label>Repeat width (in)</Label>
              <NumberField.Group className="max-w-40">
                <NumberField.DecrementButton />
                <NumberField.Input />
                <NumberField.IncrementButton />
              </NumberField.Group>
              <Description>
                One file is one repeat: {inCm(repeat)} wide
                {turned ? `, ${inCm((repeat * turned[1]) / turned[0])} high` : ""}. The default panel is {defaultRepeat} in.
              </Description>
            </NumberField>
          ) : (
            <p className="text-sm text-muted">
              A mural covers each wall: it takes the wall&apos;s height (or its width, if the artwork is narrower) and is
              cropped to fit, never stretched.
            </p>
          )}

          <TextField variant="secondary" value={sku} onChange={setSku} isRequired>
            <Label>SKU</Label>
            <Input placeholder="EM325" />
          </TextField>
          <TextField
            variant="secondary"
            value={name}
            onChange={(v) => {
              setName(v);
              setOwnName(v.trim() !== "");
            }}
            isRequired
          >
            <Label>Design name</Label>
            <Input placeholder="Tropical leaves mural" />
            <Description>
              The Drive folder will be “{sku.trim() || "SKU"} – {name.trim() || "Design name"}”.
            </Description>
          </TextField>

          {warning && (
            // on the subdued surface: an alert's own surface is the card's, so it vanished into it
            <Alert status="warning" className="bg-surface-secondary">
              <Alert.Indicator />
              <Alert.Content>
                <Alert.Description>{warning}</Alert.Description>
              </Alert.Content>
            </Alert>
          )}
          {error && (
            <Alert status="danger" className="bg-surface-secondary">
              <Alert.Indicator />
              <Alert.Content>
                <Alert.Description>{error}</Alert.Description>
              </Alert.Content>
            </Alert>
          )}
        </Card.Content>
        <Card.Footer>
          <Button fullWidth isDisabled={!ready} isPending={sending} onPress={submit}>
            {sending ? "Uploading…" : "Pick rooms and render"}
          </Button>
        </Card.Footer>
      </Card>
    </div>
  );
}
