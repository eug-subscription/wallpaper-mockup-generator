"use client";
// Settings (HANDOVER §7.2 screen 8): grouped rows, as in macOS settings (owner, 10 Dec 2026). The pattern repeat and
// the export format can change here; the rest says how the app is set up.
import { NumberField } from "@heroui/react";
import { Segment } from "@heroui-pro/react";
import Link from "next/link";
import { useState, useTransition } from "react";
import { settle } from "@/lib/settle";
import { useTab } from "@/lib/tab";
import type { About, AppSettings, ExportFormat } from "@/lib/types";
import { setExportFormat, setPatternRepeat } from "./actions";
import { Row, rows } from "./row";
import { Section } from "./section";

const cm = (inches: number) => `${Math.round(inches * 2.54)} cm`;
const px = ([w, h]: [number, number]) => `${w} × ${h}`;

// What each need of the slot plan means, under its label (HANDOVER §6.3)
const SLOT_NOTES: Record<string, string> = {
  wide: "Slot 1 is the best match, cropped landscape for Etsy’s first photo; slot 2 is another room type.",
  detail: "Texture and scale. With no detail photo left, one is a close-up of the wide room in slot 1 or 2.",
  themed: "A kids’ design gets a kids’ room, a tropical one a coastal wall, and so on.",
};

export function SettingsView({ settings, about }: { settings: AppSettings; about: About }) {
  const ex = about.exports;

  // the slot plan by need, in order: slots 1 and 2 are both wide rooms
  const plan: { need: string; label: string; slots: number[] }[] = [];
  for (const s of about.slots) {
    const need = s.need === "wide_other" ? "wide" : s.need;
    const last = plan.at(-1);
    if (last?.need === need) last.slots.push(s.slot);
    else plan.push({ need, label: need === "wide" ? "Wide room" : s.label, slots: [s.slot] });
  }

  return (
    <>
      <Section title="Defaults">
        {rows([
          <RepeatRow key="repeat" initial={settings.pattern_repeat_in} />,
          <Row
            key="ceiling"
            title="Ceiling height"
            description={`Sets a room’s scale when it’s prepared, unless the AI’s estimate differs by more than ${Math.round(about.ceiling_tolerance * 100)}%. A room’s own height is set in the fixer.`}
          >
            {about.ceiling_in / 12} ft · {cm(about.ceiling_in)}
          </Row>,
        ])}
      </Section>

      <Section title="Exports" description="Each approved image is saved to Drive twice, once for each shop, in sRGB.">
        {rows([
          <FormatRow key="format" initial={settings.export_format} quality={ex.quality} />,
          <Row
            key="etsy"
            title="Etsy"
            description={`Landscape ${px(ex.etsy.landscape)}, portrait ${px(ex.etsy.portrait)} or square ${px(ex.etsy.square)}: the shape closest to the photo, and always landscape for the first. At most ${Math.round(ex.etsy_max_bytes / 2 ** 20)} MB each.`}
          />,
          <Row key="shopify" title="Shopify" description={`Square ${px(ex.shopify)}.`} />,
          <Row
            key="cleanup"
            title="Clean-up"
            description={`A product’s images and design file are cleared from the app ${about.clear_after_days} days after it was last saved or changed. It stays in Products with its Drive folder; the files in Drive are never touched.`}
          >
            {about.clear_after_days} days
          </Row>,
        ])}
      </Section>

      <Section
        title="Choosing the 10"
        description={
          <>
            Rooms come from the design’s own Drive folder (“For murals” for a mural, “For patterns” for a pattern)
            and from “Universal”, and fill the slots in this order. A room takes a slot only when the AI rates it at
            least {about.suits} for the design; otherwise the slot gets the next best room. No room twice, and at most{" "}
            {about.max_per_room_type} of one room type. What the library is short of:{" "}
            <Link href="/library?tab=gaps" className="text-foreground underline underline-offset-2">
              Library › Gaps
            </Link>
            .
          </>
        }
      >
        {rows(
          plan.map((p) => (
            <Row
              key={p.need}
              icon={p.slots.length > 1 ? `${p.slots[0]}–${p.slots.at(-1)}` : p.slots[0]}
              title={p.label}
              description={SLOT_NOTES[p.need]}
            />
          )),
        )}
      </Section>
    </>
  );
}

// Saved as it changes: a step of the buttons, or a typed value when the field loses focus.
function RepeatRow({ initial }: { initial: number }) {
  const tab = useTab();
  const [value, setValue] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  const [, start] = useTransition();
  const save = (v: number) => {
    if (Number.isNaN(v) || v === value) return;
    setValue(v);
    start(async () => {
      const r = await settle(setPatternRepeat(tab, v));
      setError(r.ok ? null : r.error);
    });
  };
  return (
    <Row
      title="Pattern repeat"
      description={
        error ? <span className="text-danger">{error}</span> : `The width a new pattern starts with: ${cm(value)}.`
      }
    >
      <NumberField
        aria-label="Pattern repeat"
        variant="secondary"
        minValue={2}
        maxValue={200}
        step={0.5}
        value={value}
        onChange={save}
        formatOptions={{ style: "unit", unit: "inch" }}
      >
        <NumberField.Group className="w-36">
          <NumberField.DecrementButton />
          <NumberField.Input />
          <NumberField.IncrementButton />
        </NumberField.Group>
      </NumberField>
    </Row>
  );
}

// WebP by default (owner, 10 Dec 2026: both shops take it); JPG to switch back. Applies to the next files saved.
function FormatRow({ initial, quality }: { initial: ExportFormat; quality: Record<ExportFormat, number> }) {
  const tab = useTab();
  const [format, setFormat] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  const [, start] = useTransition();
  const choose = (f: ExportFormat) => {
    setFormat(f);
    start(async () => {
      const r = await settle(setExportFormat(tab, f));
      setError(r.ok ? null : r.error);
    });
  };
  const note =
    format === "webp"
      ? `WebP at quality ${quality.webp}: about a third the size of a JPG. For the files saved from now on.`
      : `JPG at quality ${quality.jpg}. For the files saved from now on.`;
  return (
    <Row title="Format" description={error ? <span className="text-danger">{error}</span> : note}>
      <Segment aria-label="Format" selectedKey={format} onSelectionChange={(k) => choose(k as ExportFormat)}>
        <Segment.Item id="webp">WebP</Segment.Item>
        <Segment.Item id="jpg">JPG</Segment.Item>
      </Segment>
    </Row>
  );
}
