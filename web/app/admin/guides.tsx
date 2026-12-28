"use client";
// The templates of a workspace's "How to measure your wall" images, one for each shop it sells in: drawn by Claude with
// the shop's name (scripts/guide_template.py) and uploaded here. Without one, its products get no such image.
import { TrashBin } from "@gravity-ui/icons";
import { Button, Tooltip } from "@heroui/react";
import { useRouter } from "next/navigation";
import { type ChangeEvent, useRef, useState, useTransition } from "react";
import { settle } from "@/lib/settle";
import type { ActionResult, AdminWorkspace, Failed, GuidePlatform } from "@/lib/types";
import { removeGuide } from "./actions";
import { Line } from "./line";

const SHOPS: { id: GuidePlatform; label: string }[] = [
  { id: "etsy", label: "Etsy" },
  { id: "shopify", label: "Shopify" },
];

async function upload(tag: string, platform: GuidePlatform, file: File): Promise<ActionResult> {
  const query = new URLSearchParams({ tag, platform });
  const res = await fetch(`/api/guides?${query}`, { method: "POST", body: file });
  if (res.ok) return { ok: true };
  const body = (await res.json().catch(() => ({}))) as Partial<Failed>;
  return { ok: false, error: body.error ?? `Upload failed (${res.status}).`, to: body.to };
}

export function Guides({ w }: { w: AdminWorkspace }) {
  return SHOPS.map((s) => <GuideLine key={s.id} w={w} platform={s.id} label={s.label} />);
}

function GuideLine({ w, platform, label }: { w: AdminWorkspace; platform: GuidePlatform; label: string }) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const has = w.guides[platform];
  const run = (what: () => Promise<ActionResult>) =>
    start(async () => {
      const r = await settle(what());
      setError(r.ok ? null : r.error);
      if (r.ok) router.refresh();
    });
  const add = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = ""; // so the same file can be chosen again
    if (file) run(() => upload(w.tag, platform, file));
  };
  return (
    <Line
      title={`Measuring guide, ${label}`}
      description={
        error ? (
          <span className="text-danger">{error}</span>
        ) : has ? (
          "Its template is here: new products get the image."
        ) : (
          "No template, so its products don’t get one."
        )
      }
    >
      {has && (
        <Tooltip>
          <Button
            isIconOnly
            size="sm"
            variant="ghost"
            aria-label={`Remove the ${label} template of ${w.name}`}
            isDisabled={pending}
            onPress={() => run(() => removeGuide(w.tag, platform))}
          >
            <TrashBin />
          </Button>
          <Tooltip.Content>Remove</Tooltip.Content>
        </Tooltip>
      )}
      <input ref={input} type="file" accept="image/png" className="hidden" onChange={add} />
      <Button
        size="sm"
        variant="secondary"
        aria-label={`${has ? "Replace" : "Upload"} the ${label} template of ${w.name}`}
        isPending={pending}
        onPress={() => input.current?.click()}
      >
        {has ? "Replace" : "Upload"}
      </Button>
    </Line>
  );
}
