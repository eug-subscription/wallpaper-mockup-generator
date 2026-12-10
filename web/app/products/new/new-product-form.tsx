"use client";
import { Picture } from "@gravity-ui/icons";
import { DropZone, Segment } from "@heroui-pro/react";
import { Alert, Button, Card, Description, Input, Label, NumberField, TextField, Tooltip } from "@heroui/react";
import { useRouter } from "next/navigation";
import { type ComponentProps, startTransition, useState } from "react";
import { inCm, resolutionWarning } from "@/lib/units";

type Kind = "pattern" | "mural";
type DropEvent = Parameters<NonNullable<ComponentProps<typeof DropZone.Area>["onDrop"]>>[0];

function nameFrom(file: string): string {
  return file
    .replace(/\.[a-z]+$/i, "")
    .replace(/[_-]+/g, " ")
    .trim();
}

// Next keeps this page alive in the background (cacheComponents), state and all, so after an upload the form starts
// again empty: a new key, applied with the navigation so the old form doesn't flash empty first.
export function NewProductForm({ defaultRepeat }: { defaultRepeat: number }) {
  const [round, setRound] = useState(0);
  return <Form key={round} defaultRepeat={defaultRepeat} onUploaded={() => setRound((n) => n + 1)} />;
}

function Form({ defaultRepeat, onUploaded }: { defaultRepeat: number; onUploaded: () => void }) {
  const router = useRouter();
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [size, setSize] = useState<[number, number] | null>(null);
  const [kind, setKind] = useState<Kind>("pattern");
  const [repeat, setRepeat] = useState(defaultRepeat); // Settings › Defaults
  const [sku, setSku] = useState("");
  const [name, setName] = useState("");
  const [ownName, setOwnName] = useState(false); // typed by the user; otherwise the name follows the file
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const choose = (f: File | undefined) => {
    if (!f) return;
    if (preview) URL.revokeObjectURL(preview);
    const url = URL.createObjectURL(f);
    const img = new Image();
    img.onload = () => setSize([img.naturalWidth, img.naturalHeight]);
    img.src = url;
    setFile(f);
    setPreview(url);
    setSize(null);
    setError(null);
    if (!ownName) setName(nameFrom(f.name));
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
  };

  const warning = size ? resolutionWarning(kind, size, repeat) : null;
  const ready = file && sku.trim() && name.trim() && (kind === "mural" || repeat >= 2);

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
    try {
      const res = await fetch("/api/products", { method: "POST", body: form });
      const body = (await res.json()) as { id?: number; error?: string };
      if (!res.ok || !body.id) throw new Error(body.error ?? `Upload failed (${res.status}).`);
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
              {/* eslint-disable-next-line @next/next/no-img-element -- a local object URL */}
              <img
                src={preview}
                alt="Design preview"
                className="max-h-[28rem] max-w-full rounded-lg object-contain lg:max-h-full"
              />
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
          <DropZone.Trigger>{file ? "Choose another" : "Choose file"}</DropZone.Trigger>
        </DropZone.Area>
        <DropZone.Input accept="image/jpeg,image/png,image/webp" onSelect={(files) => choose(files[0])} />
        {file && (
          <DropZone.FileList>
            <DropZone.FileItem>
              <DropZone.FileInfo>
                <DropZone.FileName>{file.name}</DropZone.FileName>
                <DropZone.FileMeta className="tabular-nums">
                  {size ? `${size[0]} × ${size[1]} px` : "Reading…"} · {(file.size / 2 ** 20).toFixed(1)} MB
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
              onChange={(v) => setRepeat(v ?? defaultRepeat)}
            >
              <Label>Repeat width (in)</Label>
              <NumberField.Group className="max-w-40">
                <NumberField.DecrementButton />
                <NumberField.Input />
                <NumberField.IncrementButton />
              </NumberField.Group>
              <Description>
                One file is one repeat: {inCm(repeat)} wide
                {size ? `, ${inCm((repeat * size[1]) / size[0])} high` : ""}. The default panel is {defaultRepeat} in.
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
