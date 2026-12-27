"use client";
// Settings › On every Shopify draft: what the shop says on each one beside the design's own text (api/shopify_claims.py):
// how its wallpaper goes up, what it's made of, its stock and tags. Its own to claim, so until it's set the drafts
// claim nothing.
import {
  Button,
  Chip,
  Description,
  FieldError,
  Form,
  Input,
  Label,
  ListBox,
  Modal,
  NumberField,
  Select,
  Spinner,
  TextField,
} from "@heroui/react";
import { Segment } from "@heroui-pro/react";
import { type FormEvent, useEffect, useState, useTransition } from "react";
import { settle } from "@/lib/settle";
import { useTab } from "@/lib/tab";
import type { ClaimLists, ShopifyClaims, ShopifyClaimsView } from "@/lib/types";
import { saveClaims, shopifyLists } from "./actions";
import { Row, rows } from "./row";
import { Section } from "./section";

const ENDING_MAX = 49; // api/shopify_claims.py ENDING_MAX, its full stop included
// as long as it will be: the API adds the full stop where there's none, and drops spare spaces
function endingLength(text: string): number {
  const kept = text.trim().replace(/\s+/g, " ");
  return kept.length + (kept && !/[.!]$/.test(kept) ? 1 : 0);
}
const SPELLING = { us: "US (color, gray)", uk: "UK (colour, grey)" };

export function ClaimsSection({ claims: c }: { claims: ShopifyClaimsView }) {
  const [editing, setEditing] = useState(false);
  const list = (values: string[]) => values.join(", ") || "None";
  return (
    <>
      <Section
        title="On every Shopify draft"
        description="What you say about your wallpaper on each draft, beside the design’s own text. Only what’s true of yours."
      >
        {rows([
          <Row
            key="edit"
            title={c.set ? "Set for this shop" : "Not set yet"}
            description={
              c.set
                ? "For the drafts made from now on."
                : "Drafts leave out how the wallpaper goes up, what it’s made of and your own tags, and keep the model product’s stock."
            }
          >
            <Button size="sm" variant={c.set ? "outline" : "primary"} onPress={() => setEditing(true)}>
              {c.set ? "Edit" : "Set up"}
            </Button>
          </Row>,
          ...(c.set
            ? [
                <Row key="methods" title="How it goes up" description={list(c.methods)} />,
                <Row key="materials" title="Materials" description={list(c.materials)} />,
                <Row key="sustainability" title="Sustainability" description={list(c.sustainability)} />,
                <Row
                  key="ending"
                  title="End of the search description"
                  description={c.meta_ending ? `“${c.meta_ending}”` : "None"}
                />,
                <Row
                  key="tags"
                  title="Tags"
                  description={
                    c.tags_not_kids.length
                      ? `${list(c.tags)}. Not on children’s designs: ${list(c.tags_not_kids)}`
                      : list(c.tags)
                  }
                />,
                <Row
                  key="stock"
                  title="Stock"
                  description={c.stock === null ? "As the model product has it" : `${c.stock} of each size`}
                />,
                <Row key="spelling" title="Spelling" description={c.spelling ? SPELLING[c.spelling] : ""} />,
              ]
            : []),
        ])}
      </Section>
      {editing && <ClaimsDialog claims={c} onClose={() => setEditing(false)} />}
    </>
  );
}

type Lists = Pick<ShopifyClaims, "methods" | "materials" | "sustainability" | "tags">;

function ClaimsDialog({ claims: c, onClose }: { claims: ShopifyClaimsView; onClose: () => void }) {
  const tab = useTab();
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  // what the store has, read as this opens: the app can't add to its lists
  const [store, setStore] = useState<ClaimLists | null>(null);
  const [v, setV] = useState<ShopifyClaims>({
    methods: c.methods,
    materials: c.materials,
    sustainability: c.sustainability,
    tags: c.tags,
    tags_not_kids: c.tags_not_kids,
    meta_ending: c.meta_ending,
    stock: c.stock,
    guide_alt: c.guide_alt,
    spelling: c.spelling ?? "us",
  });
  const set = (change: Partial<ShopifyClaims>) => setV((old) => ({ ...old, ...change }));

  useEffect(() => {
    let live = true;
    void settle(shopifyLists(tab)).then((r) => {
      if (!live) return;
      if (r.ok) setStore(r.data);
      else setError(r.error);
    });
    return () => {
      live = false;
    };
  }, [tab]);

  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    start(async () => {
      const r = await settle(saveClaims(tab, v));
      if (r.ok) onClose();
      else setError(r.error);
    });
  };
  const choose = (key: keyof Lists, label: string, options: string[], help?: string) => (
    <Choose label={label} options={options} value={v[key]} onChange={(x) => set({ [key]: x })} help={help} />
  );

  return (
    // not closed by a press outside it: one on a list's option, which opens over it, was taken for that
    <Modal.Backdrop isOpen isDismissable={false} onOpenChange={(open) => !open && onClose()}>
      <Modal.Container>
        <Modal.Dialog className="sm:max-w-lg">
          <Modal.CloseTrigger />
          <Modal.Header>
            <Modal.Heading>On every Shopify draft</Modal.Heading>
          </Modal.Header>
          <Modal.Body>
            {!store && !error ? (
              <Spinner className="mx-auto my-12" />
            ) : (
              <Form id="claims" className="flex flex-col gap-4" onSubmit={submit}>
                {store && (
                  <>
                    {choose("methods", "How it goes up", store.methods, "From your store’s category fields.")}
                    {choose("materials", "Materials", store.materials)}
                    {choose("sustainability", "Sustainability", store.sustainability, "Only what your supplier can back.")}
                    <TextField
                      variant="secondary"
                      value={v.meta_ending}
                      onChange={(x) => set({ meta_ending: x })}
                      maxLength={ENDING_MAX}
                      isInvalid={endingLength(v.meta_ending) > ENDING_MAX}
                    >
                      <Label>End of the search description</Label>
                      <Input placeholder="Paste the wall, hang and trim." />
                      <Description>
                        Closes each draft’s description in search results, after a sentence about the design.{" "}
                        {endingLength(v.meta_ending)} of {ENDING_MAX} characters, with its full stop.
                      </Description>
                      {/* in the description's place, which is hidden meanwhile */}
                      <FieldError>
                        {endingLength(v.meta_ending)} characters with its full stop, and it can have {ENDING_MAX}.
                      </FieldError>
                    </TextField>
                    {choose("tags", "Tags on every draft", store.tags, "Only tags your store already has.")}
                    {/* one chosen above too is on every draft, and is saved there alone (api/shopify_claims.py) */}
                    <Choose
                      label="Tags on every draft but children’s designs"
                      options={store.tags.filter((t) => !v.tags.includes(t))}
                      value={v.tags_not_kids.filter((t) => !v.tags.includes(t))}
                      onChange={(x) => set({ tags_not_kids: x })}
                    />
                    <NumberField
                      variant="secondary"
                      minValue={0}
                      maxValue={1_000_000}
                      value={v.stock ?? NaN}
                      onChange={(n) => set({ stock: Number.isNaN(n) ? null : Math.round(n) })}
                    >
                      <Label>Stock of each size</Label>
                      <NumberField.Group className="max-w-40">
                        <NumberField.Input />
                      </NumberField.Group>
                      <Description>Empty: as the model product has it.</Description>
                    </NumberField>
                    <TextField
                      variant="secondary"
                      value={v.guide_alt}
                      onChange={(x) => set({ guide_alt: x })}
                      maxLength={125}
                    >
                      <Label>Measuring guide’s alt text</Label>
                      <Input placeholder="How to measure your wall for wallpaper" />
                    </TextField>
                    <div className="flex flex-col gap-2">
                      <span id="spelling" className="text-sm font-medium">
                        Spelling
                      </span>
                      <Segment
                        aria-labelledby="spelling"
                        className="self-start"
                        selectedKey={v.spelling ?? "us"}
                        onSelectionChange={(k) => set({ spelling: k as "us" | "uk" })}
                      >
                        <Segment.Item id="us">US</Segment.Item>
                        <Segment.Item id="uk">UK</Segment.Item>
                      </Segment>
                      <p className="text-xs text-muted">Of the whole draft, the model product’s own text included.</p>
                    </div>
                  </>
                )}
                {error && <p className="text-sm text-danger">{error}</p>}
              </Form>
            )}
          </Modal.Body>
          <Modal.Footer>
            <Button slot="close" variant="secondary">
              Cancel
            </Button>
            <Button type="submit" form="claims" isDisabled={!store} isPending={pending}>
              Save
            </Button>
          </Modal.Footer>
        </Modal.Dialog>
      </Modal.Container>
    </Modal.Backdrop>
  );
}

// Several of a list; one that's set but not in the store (any more) is kept, and marked: drafts leave it out.
function Choose({
  label,
  options,
  value,
  onChange,
  help,
}: {
  label: string;
  options: string[];
  value: string[];
  onChange: (v: string[]) => void;
  help?: string;
}) {
  const missing = value.filter((x) => !options.includes(x));
  return (
    <Select
      fullWidth
      variant="secondary"
      placeholder="None"
      selectionMode="multiple"
      value={value}
      onChange={(keys) => onChange((keys as string[]).map(String))}
    >
      <Label>{label}</Label>
      <Select.Trigger>
        <Select.Value>{value.length ? value.join(", ") : "None"}</Select.Value>
        <Select.Indicator />
      </Select.Trigger>
      {help && <Description>{help}</Description>}
      <Select.Popover>
        <ListBox selectionMode="multiple" className="max-h-72 overflow-y-auto">
          {[...missing, ...options].map((x) => (
            <ListBox.Item key={x} id={x} textValue={x}>
              {x}
              {missing.includes(x) && (
                <Chip size="sm" variant="soft" color="warning">
                  Not in the store
                </Chip>
              )}
              <ListBox.ItemIndicator />
            </ListBox.Item>
          ))}
        </ListBox>
      </Select.Popover>
    </Select>
  );
}
