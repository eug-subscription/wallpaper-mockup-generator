"use client";
import { Button, Card, Description, Input, Label, NumberField, Radio, RadioGroup, TextField } from "@heroui/react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { MURAL_HEIGHT_IN, inCm, resolutionWarning } from "@/lib/units";

type Kind = "pattern" | "mural";

function nameFrom(file: string): string {
  return file
    .replace(/\.[a-z]+$/i, "")
    .replace(/[_-]+/g, " ")
    .trim();
}

export function NewProductForm() {
  const router = useRouter();
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [size, setSize] = useState<[number, number] | null>(null);
  const [kind, setKind] = useState<Kind>("pattern");
  const [repeat, setRepeat] = useState(28);
  const [sku, setSku] = useState("");
  const [name, setName] = useState("");
  const [dragging, setDragging] = useState(false);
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
    if (!name) setName(nameFrom(f.name));
  };

  const ppi = size ? (kind === "pattern" ? size[0] / repeat : size[1] / MURAL_HEIGHT_IN) : null;
  const warning = ppi === null ? null : resolutionWarning(ppi);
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
      router.push(`/products/${body.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed.");
      setSending(false);
    }
  };

  return (
    <Card>
      <Card.Content className="flex flex-col gap-6">
        <label
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            choose(e.dataTransfer.files[0]);
          }}
          className={`flex cursor-pointer flex-col items-center gap-3 rounded-2xl border-2 border-dashed px-6 py-8 text-center ${
            dragging ? "border-accent bg-accent-soft" : "border-separator bg-surface-secondary"
          }`}
        >
          <input
            type="file"
            accept="image/jpeg,image/png,image/webp"
            className="sr-only"
            onChange={(e) => choose(e.target.files?.[0])}
          />
          {preview ? (
            // eslint-disable-next-line @next/next/no-img-element -- a local object URL
            <img src={preview} alt="" className="max-h-56 max-w-full rounded-lg object-contain" />
          ) : (
            <p className="font-medium">Drop the design here, or click to choose</p>
          )}
          <p className="text-sm text-muted">
            {file
              ? `${file.name} · ${size ? `${size[0]} × ${size[1]} px` : "reading…"} · ${(file.size / 2 ** 20).toFixed(1)} MB`
              : "JPG, PNG or WebP, at full resolution (up to 200 MB). It's kept exactly as uploaded."}
          </p>
        </label>

        <RadioGroup value={kind} onChange={(v) => setKind(v as Kind)} orientation="horizontal">
          <Label>Kind</Label>
          {(["pattern", "mural"] as const).map((k) => (
            <Radio key={k} value={k}>
              <Radio.Content>
                <Radio.Control>
                  <Radio.Indicator />
                </Radio.Control>
                {k === "pattern" ? "Pattern" : "Mural"}
              </Radio.Content>
            </Radio>
          ))}
        </RadioGroup>

        {kind === "pattern" ? (
          <div className="flex flex-col gap-1">
            <NumberField
              className="w-48"
              minValue={2}
              maxValue={200}
              step={0.5}
              value={repeat}
              onChange={(v) => setRepeat(v ?? 28)}
            >
              <Label>Repeat width (in)</Label>
              <NumberField.Group>
                <NumberField.Input />
              </NumberField.Group>
            </NumberField>
            <p className="text-sm text-muted">
              One file is one repeat: {inCm(repeat)} wide
              {size ? `, ${inCm((repeat * size[1]) / size[0])} high` : ""}. The default panel is 28 in.
            </p>
          </div>
        ) : (
          <p className="text-sm text-muted">
            A mural covers each wall: it takes the wall&apos;s height (or its width, if the artwork is narrower) and is
            cropped to fit, never stretched.
          </p>
        )}

        <div className="grid gap-4 sm:grid-cols-[12rem_1fr]">
          <TextField value={sku} onChange={setSku} isRequired>
            <Label>SKU</Label>
            <Input placeholder="EM325" />
          </TextField>
          <TextField value={name} onChange={setName} isRequired>
            <Label>Design name</Label>
            <Input placeholder="Tropical leaves mural" />
            <Description>The Drive folder will be “{sku.trim() || "SKU"} – {name.trim() || "Design name"}”.</Description>
          </TextField>
        </div>

        {warning && <p className="text-sm text-warning">{warning}</p>}
        {error && <p className="text-sm text-danger">{error}</p>}
        <div>
          <Button isDisabled={!ready} isPending={sending} onPress={submit}>
            {sending ? "Uploading…" : "Pick rooms and render"}
          </Button>
        </div>
      </Card.Content>
    </Card>
  );
}
