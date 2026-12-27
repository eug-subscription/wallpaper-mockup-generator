"use client";
// Settings › Review designs: the pattern and the mural each prepared room is shown with on its library card
// (api/review_designs.py), so it's judged with real wallpaper on. With several of a kind, the rooms take them in turn.
import { Plus, TrashBin } from "@gravity-ui/icons";
import { Button, Tooltip } from "@heroui/react";
import { useRouter } from "next/navigation";
import { type ChangeEvent, useRef, useState, useTransition } from "react";
import { settle } from "@/lib/settle";
import { useTab } from "@/lib/tab";
import type { ActionResult, Failed, ReviewDesigns } from "@/lib/types";
import { removeReviewDesign } from "./actions";
import { Row, rows } from "./row";
import { Section } from "./section";

type Kind = "pattern" | "mural";
const MAX_BYTES = 200 * 2 ** 20; // api/design_files.py MAX_BYTES

async function upload(tab: string, kind: Kind, file: File): Promise<ActionResult> {
  if (file.size > MAX_BYTES) return { ok: false, error: "The design is over 200 MB, the largest file the app takes." };
  const query = new URLSearchParams({ w: tab, kind, filename: file.name });
  const res = await fetch(`/api/review-designs?${query}`, { method: "POST", body: file });
  if (res.ok) return { ok: true };
  const body = (await res.json().catch(() => ({}))) as Partial<Failed>;
  return { ok: false, error: body.error ?? `Upload failed (${res.status}).`, stale: body.stale, to: body.to };
}

export function ReviewDesignsSection({ designs }: { designs: ReviewDesigns }) {
  return (
    <Section
      title="Review designs"
      description="Each room in the library is shown with one of these on its wall, so you can judge it before you approve it. One pattern and one mural are enough. A change applies to rooms prepared from then on."
    >
      {rows([
        <KindRow key="pattern" kind="pattern" title="Pattern" designs={designs} />,
        <KindRow key="mural" kind="mural" title="Mural" designs={designs} />,
      ])}
    </Section>
  );
}

function KindRow({ kind, title, designs }: { kind: Kind; title: string; designs: ReviewDesigns }) {
  const router = useRouter();
  const tab = useTab();
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const own = designs[kind];
  const run = (what: () => Promise<ActionResult>) =>
    start(async () => {
      const r = await settle(what());
      setError(r.ok ? null : r.error);
      if (r.ok) router.refresh();
    });
  const add = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = ""; // so the same file can be chosen again
    if (file) run(() => upload(tab, kind, file));
  };
  return (
    <Row
      title={title}
      description={
        <span className="flex flex-col gap-2">
          {error && <span className="text-danger">{error}</span>}
          {own.length === 0 ? (
            <span>None yet: rooms are shown with a checkerboard.</span>
          ) : (
            <span className="flex flex-col gap-2 pt-1">
              {own.map((d) => (
                <span key={d.name} className="flex items-center gap-3">
                  {/* eslint-disable-next-line @next/next/no-img-element -- at most 640 px, through our proxy */}
                  <img
                    src={`/review-files/${kind}/${encodeURIComponent(d.name)}?w=${encodeURIComponent(designs.tag)}&v=${d.at}`}
                    alt=""
                    className="size-10 shrink-0 rounded-lg bg-surface-secondary object-cover"
                  />
                  <span className="min-w-0 flex-1 truncate" title={d.name}>
                    {d.name}
                  </span>
                  <Tooltip>
                    <Button
                      isIconOnly
                      size="sm"
                      variant="ghost"
                      aria-label={`Remove ${d.name}`}
                      isDisabled={pending}
                      onPress={() => run(() => removeReviewDesign(tab, kind, d.name))}
                    >
                      <TrashBin />
                    </Button>
                    <Tooltip.Content>Remove</Tooltip.Content>
                  </Tooltip>
                </span>
              ))}
            </span>
          )}
        </span>
      }
    >
      <input ref={input} type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={add} />
      <Button
        size="sm"
        variant={own.length ? "outline" : "primary"}
        isPending={pending}
        isDisabled={own.length >= designs.most}
        onPress={() => input.current?.click()}
      >
        <Plus className="size-3.5" />
        Add
      </Button>
    </Row>
  );
}
