"use client";
// Settings › Shopify (SHOPIFY_PLAN.md): the shop's custom app (its store, client ID and secret), the model product
// each draft is copied from, per kind, and the materials guide in the shop's Files; Check, Edit and Disconnect.
import { ArrowUpRightFromSquare, ChevronDown } from "@gravity-ui/icons";
import {
  AlertDialog,
  Button,
  Chip,
  Description,
  Dropdown,
  Form,
  Input,
  Label,
  Modal,
  Separator,
  TextField,
} from "@heroui/react";
import { ItemCard } from "@heroui-pro/react";
import { useRouter } from "next/navigation";
import { type FormEvent, type ReactNode, useState, useTransition } from "react";
import { day, when } from "@/lib/product-display";
import { settle } from "@/lib/settle";
import { useTab } from "@/lib/tab";
import type { ShopifyModelCheck, ShopifySetup, ShopifyStatus } from "@/lib/types";
import { checkShopify, disconnectShopify, saveShopify } from "./actions";
import { Section } from "./section";

const KINDS = [
  { kind: "mural", label: "Mural model" },
  { kind: "pattern", label: "Pattern model" },
] as const;

function Link({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      className="mt-0.5 inline-flex w-fit max-w-full items-center gap-1 text-xs text-muted hover:text-foreground"
    >
      <span className="truncate">{children}</span>
      <ArrowUpRightFromSquare className="size-3 shrink-0" />
    </a>
  );
}

// what Check found about a model: its SKU and variants, the opening paragraphs each draft replaces with its own, and
// where the fixed text starts, which each draft keeps
function modelFacts(c: ShopifyModelCheck | undefined): string {
  if (!c) return "";
  if (!c.ok) return c.error ?? "Not found";
  const facts = [c.sku, c.variants && `${c.variants} variants`, c.channels && `${c.channels} channels`];
  const opening = c.paragraphs === 1 ? "first paragraph," : `first ${c.paragraphs} paragraphs, up to`;
  const text = !c.fixed_starts
    ? "no fixed text found"
    : c.last_paragraph // a Check from before 27 Dec 2026 has none
      ? `drafts replace its ${opening} “${c.last_paragraph}”, and keep the rest, from “${c.fixed_starts}”`
      : `fixed text starts “${c.fixed_starts}”`;
  return [...facts, text].filter(Boolean).join(" · ");
}

export function ShopifySection({ shopify: s }: { shopify: ShopifyStatus }) {
  const router = useRouter();
  const tab = useTab();
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [asking, setAsking] = useState(false);
  const check = s.check;
  const problems = [
    check?.error,
    check?.missing_scopes?.length ? `The app lacks access: ${check.missing_scopes.join(", ")}.` : null,
    ...KINDS.map(({ kind, label }) => {
      const m = check?.models?.[kind];
      return m && !m.ok ? `${label}: ${m.error}.` : null;
    }),
    check?.materials && !check.materials.ok ? `Materials guide: ${check.materials.error}.` : null,
  ].filter(Boolean);

  const recheck = () =>
    start(async () => {
      const r = await settle(checkShopify(tab));
      setError(r.ok ? null : r.error);
      if (r.ok || !r.stale) router.refresh();
    });

  return (
    <>
      <Section
        title="Shopify"
        description="Save also makes a draft product here, copied from the model product for the kind. The app only adds drafts and fills in its own; it never changes a live product."
        note={error && <p className="text-danger">{error}</p>}
      >
        {!s.connected ? (
          <ItemCard>
            <ItemCard.Content>
              <ItemCard.Title>Not connected</ItemCard.Title>
              <ItemCard.Description className="whitespace-normal">
                {s.configured
                  ? "Save makes no drafts until the shop’s app is connected: its client ID and secret from Shopify’s Dev Dashboard, the two model products and the materials guide."
                  : "APP_ENCRYPTION_KEY is missing, so the app’s secret can’t be stored."}
              </ItemCard.Description>
            </ItemCard.Content>
            {s.configured && (
              <ItemCard.Action>
                <Button size="sm" onPress={() => setEditing(true)}>
                  Connect
                </Button>
              </ItemCard.Action>
            )}
          </ItemCard>
        ) : (
          <>
            <ItemCard>
              <ItemCard.Content>
                <ItemCard.Title>{s.shop_name || s.store}</ItemCard.Title>
                <ItemCard.Description className="whitespace-normal">
                  {s.store} · connected {s.connected_by && `by ${s.connected_by}`}{" "}
                  {s.connected_at && `on ${day(s.connected_at)}`}
                </ItemCard.Description>
              </ItemCard.Content>
              <ItemCard.Action className="flex items-center gap-3">
                <Chip size="sm" variant="soft" color={check?.ok ? "success" : "warning"} className="max-sm:hidden">
                  {check?.ok ? "Connected" : "Check failed"}
                </Chip>
                <Dropdown>
                  <Button size="sm" variant="outline" isPending={pending}>
                    Manage
                    <ChevronDown className="size-3" />
                  </Button>
                  <Dropdown.Popover placement="bottom end">
                    <Dropdown.Menu
                      onAction={(key) => (key === "edit" ? setEditing(true) : key === "disconnect" && setAsking(true))}
                    >
                      <Dropdown.Item id="edit" textValue="Edit">
                        <Label>Edit</Label>
                      </Dropdown.Item>
                      <Dropdown.Item id="disconnect" textValue="Disconnect" variant="danger">
                        <Label>Disconnect</Label>
                      </Dropdown.Item>
                    </Dropdown.Menu>
                  </Dropdown.Popover>
                </Dropdown>
              </ItemCard.Action>
            </ItemCard>
            {KINDS.map(({ kind, label }) => {
              const m = s.models?.[kind];
              const c = check?.models?.[kind];
              return [
                <Separator key={`s-${kind}`} />,
                <ItemCard key={kind}>
                  <ItemCard.Content>
                    <ItemCard.Title>{label}</ItemCard.Title>
                    {m ? <Link href={m.url}>{m.title}</Link> : <ItemCard.Description>Not set</ItemCard.Description>}
                    <ItemCard.Description className={`whitespace-normal ${c && !c.ok ? "text-warning" : ""}`}>
                      {modelFacts(c)}
                      {c?.warnings?.length ? ` · ${c.warnings.join("; ")}` : ""}
                    </ItemCard.Description>
                  </ItemCard.Content>
                </ItemCard>,
              ];
            })}
            <Separator />
            <ItemCard>
              <ItemCard.Content>
                <ItemCard.Title>Materials guide</ItemCard.Title>
                {s.materials ? (
                  <Link href={s.materials.url}>{s.materials.name}</Link>
                ) : (
                  <ItemCard.Description>Not set</ItemCard.Description>
                )}
                <ItemCard.Description className="whitespace-normal">
                  The same picture on every draft, attached from the shop’s Files, never uploaded again.
                </ItemCard.Description>
              </ItemCard.Content>
            </ItemCard>
            <Separator />
            <ItemCard>
              <ItemCard.Content>
                <ItemCard.Title>Check</ItemCard.Title>
                <ItemCard.Description className={`whitespace-normal ${problems.length ? "text-warning" : ""}`}>
                  {problems.length
                    ? problems.join(" ")
                    : `The app’s access, both models and the guide were fine on ${when(s.checked_at ?? null)}.`}
                </ItemCard.Description>
              </ItemCard.Content>
              <ItemCard.Action>
                <Button size="sm" variant="outline" isPending={pending} onPress={recheck}>
                  Check
                </Button>
              </ItemCard.Action>
            </ItemCard>
          </>
        )}
      </Section>
      {editing && <ShopifyDialog shopify={s} onClose={() => setEditing(false)} />}
      <AlertDialog.Backdrop isOpen={asking} onOpenChange={setAsking}>
        <AlertDialog.Container>
          <AlertDialog.Dialog className="sm:max-w-[420px]">
            <AlertDialog.Header>
              <AlertDialog.Icon status="danger" />
              <AlertDialog.Heading>Disconnect Shopify?</AlertDialog.Heading>
            </AlertDialog.Header>
            <AlertDialog.Body>
              <p>Save stops making Shopify drafts until you connect again. Nothing in Shopify changes.</p>
            </AlertDialog.Body>
            <AlertDialog.Footer>
              <Button slot="close" variant="tertiary">
                Cancel
              </Button>
              <Button
                slot="close"
                variant="danger"
                onPress={() =>
                  start(async () => {
                    const r = await settle(disconnectShopify(tab));
                    setError(r.ok ? null : r.error);
                    if (r.ok || !r.stale) router.refresh();
                  })
                }
              >
                Disconnect
              </Button>
            </AlertDialog.Footer>
          </AlertDialog.Dialog>
        </AlertDialog.Container>
      </AlertDialog.Backdrop>
    </>
  );
}

// Connect or edit: checked by the API before it's saved, so a saved connection works.
function ShopifyDialog({ shopify: s, onClose }: { shopify: ShopifyStatus; onClose: () => void }) {
  const router = useRouter();
  const tab = useTab();
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [v, setV] = useState<ShopifySetup>({
    store: s.store ?? "",
    client_id: s.client_id ?? "",
    client_secret: "",
    mural_model: s.models?.mural?.url ?? "",
    pattern_model: s.models?.pattern?.url ?? "",
    materials: s.materials?.url ?? "",
  });
  const set = (k: keyof ShopifySetup) => (value: string) => setV((old) => ({ ...old, [k]: value }));
  const keepsSecret = s.connected && v.store === s.store && v.client_id === s.client_id;
  const ready =
    [v.store, v.client_id, v.mural_model, v.pattern_model, v.materials].every((x) => x.trim()) &&
    (keepsSecret || v.client_secret.trim() !== "");
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!ready) return;
    start(async () => {
      const r = await settle(saveShopify(tab, v));
      if (!r.ok) return setError(r.error);
      router.refresh();
      onClose();
    });
  };
  return (
    <Modal.Backdrop isOpen onOpenChange={(open) => !open && onClose()}>
      <Modal.Container>
        <Modal.Dialog className="sm:max-w-lg">
          <Modal.CloseTrigger />
          <Modal.Header>
            <Modal.Heading>{s.connected ? "Edit the Shopify connection" : "Connect Shopify"}</Modal.Heading>
          </Modal.Header>
          <Modal.Body>
            <Form id="shopify" className="flex flex-col gap-4" onSubmit={submit}>
              <TextField variant="secondary" value={v.store} onChange={set("store")} isRequired autoFocus>
                <Label>Store</Label>
                <Input placeholder="your-store.myshopify.com" />
                <Description>Its myshopify.com address, not the shop’s own domain.</Description>
              </TextField>
              <TextField variant="secondary" value={v.client_id} onChange={set("client_id")} isRequired>
                <Label>Client ID</Label>
                <Input autoComplete="off" />
              </TextField>
              <TextField variant="secondary" value={v.client_secret} onChange={set("client_secret")} type="password">
                <Label>Client secret</Label>
                <Input autoComplete="new-password" placeholder={keepsSecret ? "Saved: leave empty to keep it" : ""} />
                <Description>Both are under the app’s Settings in Shopify’s Dev Dashboard. Stored encrypted.</Description>
              </TextField>
              <TextField variant="secondary" value={v.mural_model} onChange={set("mural_model")} isRequired>
                <Label>Mural model product</Label>
                <Input placeholder="Its link in the Shopify admin, or its SKU" />
              </TextField>
              <TextField variant="secondary" value={v.pattern_model} onChange={set("pattern_model")} isRequired>
                <Label>Pattern model product</Label>
                <Input placeholder="Its link in the Shopify admin, or its SKU" />
                <Description>Drafts copy the model’s sizes, prices and settings; the app writes the rest.</Description>
              </TextField>
              <TextField variant="secondary" value={v.materials} onChange={set("materials")} isRequired>
                <Label>Materials guide</Label>
                <Input placeholder="materials-guide.jpg" />
                <Description>Its file name in the shop’s Files, or its link.</Description>
              </TextField>
              {error && <p className="text-sm text-danger">{error}</p>}
            </Form>
          </Modal.Body>
          <Modal.Footer>
            <Button slot="close" variant="secondary">
              Cancel
            </Button>
            <Button type="submit" form="shopify" isDisabled={!ready} isPending={pending}>
              Check and save
            </Button>
          </Modal.Footer>
        </Modal.Dialog>
      </Modal.Container>
    </Modal.Backdrop>
  );
}
