"use client";
import {
  Button,
  Card,
  Chip,
  Label,
  NumberField,
  Spinner,
  Switch,
  Tabs,
  ToggleButton,
  ToggleButtonGroup,
} from "@heroui/react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { AutoRefresh } from "@/lib/auto-refresh";
import { KIND_LABEL, fileName, kindOf, title, type Kind } from "@/lib/display";
import { BLOCKING, STATE_COLOR, STATE_LABEL, issueLabel } from "@/lib/issues";
import { fileUrl, type ActionResult, type Library, type MockupSummary } from "@/lib/types";
import { approve, prepare, prepareNext, setAutoPrepare, syncDrive } from "./actions";

// `always`: shown even when empty; the rest appear only when they hold something (or are open).
const TABS: { id: string; label: string; always?: boolean; match: (m: MockupSummary) => boolean }[] = [
  {
    id: "review",
    label: "To review",
    always: true,
    match: (m) => (m.state === "ready" && !m.approved) || m.state === "needs_fix",
  },
  { id: "approved", label: "Approved", always: true, match: (m) => m.state === "ready" && m.approved },
  { id: "needs_fix", label: "Needs a fix", match: (m) => m.state === "needs_fix" },
  { id: "preparing", label: "Preparing", match: (m) => m.state === "preparing" },
  { id: "failed", label: "Failed", match: (m) => m.state === "failed" },
  { id: "excluded", label: "Excluded", match: (m) => m.state === "excluded" },
  { id: "new", label: "Not prepared", always: true, match: (m) => m.state === "new" },
  { id: "all", label: "All prepared", match: (m) => m.state !== "new" },
];

const KINDS: { id: "all" | Kind; label: string }[] = [
  { id: "all", label: "All" },
  { id: "murals", label: "Murals" },
  { id: "patterns", label: "Patterns" },
];

function useAction() {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const run = (fn: () => Promise<ActionResult>) =>
    start(async () => {
      const r = await fn();
      setError(r.ok ? null : r.error);
      router.refresh();
    });
  return { pending, error, run };
}

export function LibraryView({
  library,
  autoPrepare,
  initialTab,
}: {
  library: Library;
  autoPrepare: boolean;
  initialTab: string;
}) {
  const router = useRouter();
  const [tab, setTab] = useState(TABS.some((t) => t.id === initialTab) ? initialTab : "review");
  const [kind, setKind] = useState<"all" | Kind>("all");
  const [next, setNext] = useState(20);
  const { pending, error, run } = useAction();
  const { mockups, counts } = library;
  const inKind = mockups.filter((m) => kind === "all" || kindOf(m.name) === kind);
  const current = TABS.find((t) => t.id === tab)!;
  const shown = inKind.filter(current.match);
  const tabs = TABS.filter((t) => t.always || t.id === tab || inKind.some(t.match));

  const choose = (key: string) => {
    setTab(key);
    router.replace(`/library?tab=${key}`, { scroll: false });
  };

  return (
    <main className="mx-auto flex w-full max-w-7xl flex-col gap-8 px-6 pt-10 pb-16">
      <AutoRefresh active={(counts.preparing ?? 0) > 0} />
      <header className="flex flex-wrap items-center justify-between gap-6">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight">Mockup library</h1>
          <p className="text-sm text-muted">Room photos from Drive, prepared for wallpaper mockups.</p>
        </div>
        <div className="flex flex-wrap items-center gap-5">
          <Switch isSelected={autoPrepare} onChange={(on) => run(() => setAutoPrepare(on))}>
            <Switch.Content>
              <span className="text-sm">Auto-prepare new photos</span>
              <Switch.Control>
                <Switch.Thumb />
              </Switch.Control>
            </Switch.Content>
          </Switch>
          <Button variant="outline" isPending={pending} onPress={() => run(syncDrive)}>
            Sync with Drive
          </Button>
        </div>
      </header>

      <div className="flex min-w-0 flex-col gap-6">
        <div className="flex min-w-0 flex-wrap items-center justify-between gap-4">
          <Tabs selectedKey={tab} onSelectionChange={(k) => choose(String(k))} className="min-w-0 max-w-full">
            <Tabs.ListContainer className="w-fit max-w-full overflow-x-auto">
              <Tabs.List aria-label="Filter by state">
                {tabs.map((t) => (
                  <Tabs.Tab key={t.id} id={t.id} className="gap-2 whitespace-nowrap">
                    {t.label}
                    <span className="text-xs tabular-nums opacity-60">{inKind.filter(t.match).length}</span>
                    <Tabs.Indicator />
                  </Tabs.Tab>
                ))}
              </Tabs.List>
            </Tabs.ListContainer>
          </Tabs>
          <ToggleButtonGroup
            aria-label="Filter by folder"
            selectionMode="single"
            disallowEmptySelection
            selectedKeys={[kind]}
            onSelectionChange={(keys) => setKind([...keys][0] as "all" | Kind)}
          >
            {KINDS.map((k, i) => (
              <ToggleButton key={k.id} id={k.id}>
                {i > 0 && <ToggleButtonGroup.Separator />}
                {k.label}
              </ToggleButton>
            ))}
          </ToggleButtonGroup>
        </div>
        {error && <p className="text-sm text-danger">{error}</p>}

        {tab === "new" && (counts.new ?? 0) > 0 && (
          <div className="flex flex-wrap items-end gap-3">
            <NumberField
              className="w-32"
              minValue={1}
              maxValue={500}
              value={next}
              onChange={(v) => setNext(v ?? 1)}
            >
              <Label>Prepare the next</Label>
              <NumberField.Group>
                <NumberField.Input />
              </NumberField.Group>
            </NumberField>
            <Button variant="secondary" isPending={pending} onPress={() => run(() => prepareNext(next))}>
              Prepare
            </Button>
            <p className="pb-2 text-sm text-muted">Fresh AI calls, about $0.15 each.</p>
          </div>
        )}

        {shown.length === 0 ? (
          <div className="flex flex-col items-center gap-1 rounded-3xl bg-surface-secondary px-6 py-16 text-center">
            <p className="font-medium">Nothing here</p>
            <p className="text-sm text-muted">No mockups in this view{kind === "all" ? "" : " for this folder"}.</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {shown.map((m) =>
              tab === "new" ? (
                <PhotoCard key={m.id} m={m} pending={pending} onPrepare={() => run(() => prepare(m.id))} />
              ) : (
                <MockupCard key={m.id} m={m} pending={pending} onApprove={() => run(() => approve(m.id))} />
              ),
            )}
          </div>
        )}
      </div>
    </main>
  );
}

function Picture({ m }: { m: MockupSummary }) {
  const kind = kindOf(m.name);
  return (
    <Link href={`/library/${m.id}`} className="relative block aspect-[4/3] overflow-hidden bg-surface-secondary">
      {m.thumb ? (
        // eslint-disable-next-line @next/next/no-img-element -- served by our own proxy, already sized
        <img src={fileUrl(m, m.thumb)} alt="" className="absolute inset-0 h-full w-full object-cover" loading="lazy" />
      ) : (
        <div className="flex h-full items-center justify-center text-sm text-muted">
          {m.state === "preparing" ? <Spinner size="sm" /> : "No picture yet"}
        </div>
      )}
      {kind && (
        <span className="absolute top-3 left-3 rounded-full border border-white/20 bg-black/40 px-2.5 py-0.5 text-xs font-medium text-white backdrop-blur-md">
          {KIND_LABEL[kind]}
        </span>
      )}
    </Link>
  );
}

function MockupCard({ m, pending, onApprove }: { m: MockupSummary; pending: boolean; onApprove: () => void }) {
  const issues = m.issues.map((i) => (BLOCKING.has(i) ? `${issueLabel(i)} (blocking)` : issueLabel(i)));
  return (
    <Card className="gap-0 overflow-hidden p-0">
      <Picture m={m} />
      <div className="flex flex-1 flex-col gap-3 p-4">
        <div className="flex items-baseline justify-between gap-3">
          <Link href={`/library/${m.id}`} className="truncate font-medium" title={m.name}>
            {title(m)}
          </Link>
          <span className="shrink-0 text-xs tabular-nums text-muted">#{m.id}</span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {m.approved ? (
            <Chip size="sm" variant="soft" color="success">
              Approved
            </Chip>
          ) : (
            <Chip size="sm" variant="soft" color={STATE_COLOR[m.state]}>
              {STATE_LABEL[m.state]}
            </Chip>
          )}
          {m.fixed && <Chip size="sm">Fixed</Chip>}
          {m.excluded_by_admin && <Chip size="sm">By hand</Chip>}
          {m.confidence !== null && m.state !== "preparing" && (
            <span className="ms-auto text-xs tabular-nums text-muted">{Math.round(m.confidence * 100)}%</span>
          )}
        </div>
        {issues.length > 0 && <p className="line-clamp-2 text-xs text-muted">{issues.join(" · ")}</p>}
        {m.state === "failed" && m.error && <p className="line-clamp-2 text-xs text-danger">{m.error}</p>}
        {m.state === "ready" && !m.approved && (
          <Button fullWidth variant="secondary" className="mt-auto" isPending={pending} onPress={onApprove}>
            Approve
          </Button>
        )}
      </div>
    </Card>
  );
}

function PhotoCard({ m, pending, onPrepare }: { m: MockupSummary; pending: boolean; onPrepare: () => void }) {
  return (
    <Card className="gap-0 overflow-hidden p-0">
      <Picture m={m} />
      <div className="flex items-center justify-between gap-3 p-4">
        <span className="truncate text-sm text-muted" title={m.name}>
          {fileName(m.name)}
        </span>
        <Button size="sm" variant="secondary" isPending={pending} onPress={onPrepare}>
          Prepare
        </Button>
      </div>
    </Card>
  );
}
