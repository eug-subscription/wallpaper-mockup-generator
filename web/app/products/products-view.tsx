"use client";
// The Products page (HANDOVER §7.2 screen 5): status tabs, Murals or Patterns and a search by SKU or name, kept in
// the address so Back returns to them, and the products as a list (sortable) or a grid. Phones always get the grid.
import { ArrowUpRightFromSquare, LayoutCellsLarge, ListUl } from "@gravity-ui/icons";
import { DataGrid, type DataGridColumn, EmptyState } from "@heroui-pro/react";
import { Button, Card, Chip, SearchField, Tabs, ToggleButton, ToggleButtonGroup, Tooltip } from "@heroui/react";
import { buttonVariants } from "@heroui/styles";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { OneLine } from "@/lib/one-line";
import { PRODUCTS_VIEW_COOKIE, day, productColor, productLabel, when } from "@/lib/product-display";
import { previewUrl, type ProductSummary } from "@/lib/types";

type View = "list" | "grid";
type Kind = "all" | ProductSummary["kind"];

// The first three always show; the last two only while they hold something (or are open), so the others never move.
const TABS: { id: string; label: string; always?: boolean; match: (p: ProductSummary) => boolean }[] = [
  { id: "all", label: "All", always: true, match: () => true },
  { id: "review", label: "In review", always: true, match: (p) => p.status === "review" && !p.cleared_at },
  { id: "saved", label: "Saved", always: true, match: (p) => p.status === "saved" },
  {
    id: "working",
    label: "In progress",
    match: (p) => p.status === "selecting" || p.status === "rendering" || p.status === "saving",
  },
  { id: "failed", label: "Failed", match: (p) => p.status === "failed" && !p.cleared_at },
];

const KINDS: { id: Kind; label: string }[] = [
  { id: "all", label: "All" },
  { id: "mural", label: "Murals" },
  { id: "pattern", label: "Patterns" },
];

const KIND_LABEL = { mural: "Mural", pattern: "Pattern" };

const VIEWS: { id: View; label: string; icon: typeof ListUl }[] = [
  { id: "list", label: "List", icon: ListUl },
  { id: "grid", label: "Grid", icon: LayoutCellsLarge },
];

export function ProductsView({
  products,
  initialView,
  initial,
}: {
  products: ProductSummary[];
  initialView: View;
  initial: { tab: string; kind: string; q: string };
}) {
  const [view, setView] = useState(initialView);
  const [tab, setTab] = useState(TABS.some((t) => t.id === initial.tab) ? initial.tab : "all");
  const [kind, setKind] = useState<Kind>(KINDS.some((k) => k.id === initial.kind) ? (initial.kind as Kind) : "all");
  const [q, setQ] = useState(initial.q);

  // in the address without a server round trip, so Back from a product returns to the same filters
  useEffect(() => {
    const params = new URLSearchParams();
    if (tab !== "all") params.set("tab", tab);
    if (kind !== "all") params.set("kind", kind);
    if (q) params.set("q", q);
    const query = params.toString();
    window.history.replaceState(null, "", query ? `?${query}` : window.location.pathname);
  }, [tab, kind, q]);

  const needle = q.trim().toLowerCase();
  const found = products.filter(
    (p) =>
      (kind === "all" || p.kind === kind) &&
      (!needle || p.sku.toLowerCase().includes(needle) || p.name.toLowerCase().includes(needle)),
  );
  const current = TABS.find((t) => t.id === tab)!;
  const shown = found.filter(current.match);
  const tabs = TABS.filter((t) => t.always || t.id === tab || found.some(t.match));

  const chooseView = (v: View) => {
    setView(v);
    document.cookie = `${PRODUCTS_VIEW_COOKIE}=${v}; path=/; max-age=31536000; samesite=lax`;
  };
  const clear = () => {
    setTab("all");
    setKind("all");
    setQ("");
  };

  const grid = <ProductGrid products={shown} />;
  return (
    <div className="flex min-w-0 flex-col gap-6">
      <div className="flex min-w-0 flex-wrap items-center justify-between gap-4">
        <div className="flex min-w-0 flex-wrap items-center gap-4">
          <Tabs selectedKey={tab} onSelectionChange={(k) => setTab(String(k))} className="max-w-full min-w-0">
            <Tabs.ListContainer className="w-fit max-w-full overflow-x-auto">
              <Tabs.List aria-label="Filter by status">
                {tabs.map((t) => (
                  <Tabs.Tab key={t.id} id={t.id} className="gap-2 whitespace-nowrap">
                    {t.label}
                    <span className="text-xs tabular-nums opacity-60">{found.filter(t.match).length}</span>
                    <Tabs.Indicator />
                  </Tabs.Tab>
                ))}
              </Tabs.List>
            </Tabs.ListContainer>
          </Tabs>
          <ToggleButtonGroup
            aria-label="Filter by kind"
            selectionMode="single"
            disallowEmptySelection
            selectedKeys={[kind]}
            onSelectionChange={(keys) => setKind([...keys][0] as Kind)}
          >
            {KINDS.map((k, i) => (
              <ToggleButton key={k.id} id={k.id}>
                {i > 0 && <ToggleButtonGroup.Separator />}
                {k.label}
              </ToggleButton>
            ))}
          </ToggleButtonGroup>
        </div>
        <div className="flex w-full items-center gap-3 sm:w-auto">
          <SearchField aria-label="Search products" value={q} onChange={setQ} className="w-full sm:w-64">
            <SearchField.Group>
              <SearchField.SearchIcon />
              <SearchField.Input placeholder="Search SKU or name" />
              <SearchField.ClearButton />
            </SearchField.Group>
          </SearchField>
          {/* phones always get the grid: a wide table doesn't fit */}
          <ToggleButtonGroup
            aria-label="View"
            selectionMode="single"
            disallowEmptySelection
            selectedKeys={[view]}
            onSelectionChange={(keys) => chooseView([...keys][0] as View)}
            className="max-md:hidden"
          >
            {VIEWS.map(({ id, label, icon: Icon }, i) => (
              <Tooltip key={id} delay={300}>
                <ToggleButton id={id} isIconOnly aria-label={label}>
                  {i > 0 && <ToggleButtonGroup.Separator />}
                  <Icon />
                </ToggleButton>
                <Tooltip.Content>{label}</Tooltip.Content>
              </Tooltip>
            ))}
          </ToggleButtonGroup>
        </div>
      </div>

      {shown.length === 0 ? (
        <Card>
          <EmptyState>
            <EmptyState.Header>
              <EmptyState.Title>{products.length ? "No products match" : "No products yet"}</EmptyState.Title>
              <EmptyState.Description>
                {products.length ? "Try another search or filter." : "Start with a design."}
              </EmptyState.Description>
            </EmptyState.Header>
            <EmptyState.Content>
              {products.length ? (
                <Button variant="outline" onPress={clear}>
                  Show all products
                </Button>
              ) : (
                <Link href="/products/new" className={buttonVariants()}>
                  New product
                </Link>
              )}
            </EmptyState.Content>
          </EmptyState>
        </Card>
      ) : view === "grid" ? (
        grid
      ) : (
        <>
          <div className="max-md:hidden">
            <ProductTable products={shown} />
          </div>
          <div className="md:hidden">{grid}</div>
        </>
      )}
    </div>
  );
}

// The design at most 640 px (thumb.jpg), loaded as it scrolls into view; never the file as uploaded.
function Thumb({ p, className }: { p: ProductSummary; className: string }) {
  return (
    <div className={`overflow-hidden bg-surface-secondary ${className}`}>
      {/* eslint-disable-next-line @next/next/no-img-element -- served by our own proxy, already sized */}
      <img
        src={previewUrl(p.id, "thumb.jpg")}
        alt=""
        loading="lazy"
        decoding="async"
        className="h-full w-full object-cover"
        onError={(e) => (e.currentTarget.style.visibility = "hidden")}
      />
    </div>
  );
}

function StatusChip({ p }: { p: ProductSummary }) {
  return (
    <Chip size="sm" variant="soft" color={productColor(p)} className="whitespace-nowrap">
      {productLabel(p)}
    </Chip>
  );
}

function DriveButton({ p, className }: { p: ProductSummary; className?: string }) {
  return (
    <Tooltip delay={300}>
      <Button
        isIconOnly
        size="sm"
        variant="ghost"
        aria-label="Open in Drive"
        className={className}
        onPress={() => p.drive_url && window.open(p.drive_url, "_blank", "noopener")}
      >
        <ArrowUpRightFromSquare />
      </Button>
      <Tooltip.Content>Open “{p.drive_folder}” in Drive</Tooltip.Content>
    </Tooltip>
  );
}

const bySku = (a: ProductSummary, b: ProductSummary) =>
  a.sku.localeCompare(b.sku, "en", { numeric: true, sensitivity: "base" });

const COLUMNS: DataGridColumn<ProductSummary>[] = [
  {
    id: "product",
    header: "Product",
    isRowHeader: true,
    allowsSorting: true,
    sortFn: bySku,
    cell: (p) => (
      <div className="flex min-w-0 items-center gap-3">
        <Thumb
          p={p}
          className="h-12 w-16 shrink-0 rounded-lg outline -outline-offset-1 outline-black/5 dark:outline-white/10"
        />
        <div className="flex max-w-sm min-w-0 flex-col">
          <span className="truncate font-medium">{p.sku}</span>
          <OneLine text={p.name} className="text-sm text-muted" />
        </div>
      </div>
    ),
  },
  { id: "kind", header: "Kind", cell: (p) => KIND_LABEL[p.kind] },
  { id: "status", header: "Status", cell: (p) => <StatusChip p={p} /> },
  {
    id: "approved",
    header: "Approved",
    allowsSorting: true,
    sortFn: (a, b) => a.approved - b.approved,
    cellClassName: "whitespace-nowrap tabular-nums",
    cell: (p) => (p.slots ? `${p.approved} of ${p.slots}` : "–"),
  },
  {
    id: "created",
    header: "Created",
    allowsSorting: true,
    sortFn: (a, b) => a.id - b.id,
    cell: (p) => (
      <div className="flex flex-col whitespace-nowrap">
        <span className="tabular-nums">{when(p.created_at)}</span>
        <span className="text-xs text-muted">{p.created_by}</span>
      </div>
    ),
  },
  {
    id: "drive",
    header: <span className="sr-only">Drive</span>,
    align: "end",
    cell: (p) => p.drive_url && <DriveButton p={p} />,
  },
];

function ProductTable({ products }: { products: ProductSummary[] }) {
  const router = useRouter();
  return (
    <DataGrid
      aria-label="Products"
      columns={COLUMNS}
      data={products}
      getRowId={(p) => p.id}
      defaultSortDescriptor={{ column: "created", direction: "descending" }}
      onRowAction={(id) => router.push(`/products/${id}`)}
      className="[&_tbody_tr]:cursor-[var(--cursor-interactive)]"
    />
  );
}

function ProductGrid({ products }: { products: ProductSummary[] }) {
  return (
    <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
      {products.map((p) => (
        <ProductCard key={p.id} p={p} />
      ))}
    </div>
  );
}

function ProductCard({ p }: { p: ProductSummary }) {
  return (
    <Card className="relative gap-0 overflow-hidden p-0">
      <Link
        href={`/products/${p.id}`}
        className="flex flex-col outline-none focus-visible:ring-2 focus-visible:ring-focus focus-visible:ring-inset"
      >
        <Thumb p={p} className="aspect-[4/3]" />
        <div className="flex flex-col gap-1 p-4">
          <span className="truncate pr-8 font-medium">{p.sku}</span>
          <span className="truncate text-sm text-muted" title={p.name}>
            {p.name}
          </span>
          <span className="text-sm text-muted tabular-nums">
            {KIND_LABEL[p.kind]}
            {p.slots > 0 && ` · ${p.approved} of ${p.slots} approved`}
          </span>
          <div className="mt-2 flex items-center justify-between gap-3">
            <StatusChip p={p} />
            <span className="text-xs text-muted tabular-nums">{day(p.created_at)}</span>
          </div>
        </div>
      </Link>
      {/* beside the SKU, just under the picture, but outside the link: a button can't sit inside one */}
      {p.drive_url && (
        <div className="pointer-events-none absolute inset-x-0 top-0 aspect-[4/3]">
          <DriveButton p={p} className="pointer-events-auto absolute top-full right-2.5 mt-2.5" />
        </div>
      )}
    </Card>
  );
}
