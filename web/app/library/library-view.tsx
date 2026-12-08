"use client";
import { Button, Card, Chip, Label, NumberField, Spinner, Switch, Tabs } from "@heroui/react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { AutoRefresh } from "@/lib/auto-refresh";
import { BLOCKING, STATE_COLOR, STATE_LABEL, issueLabel } from "@/lib/issues";
import { fileUrl, type ActionResult, type Library, type MockupSummary } from "@/lib/types";
import { approve, prepare, prepareNext, setAutoPrepare, syncDrive } from "./actions";

const TABS: { id: string; label: string; match: (m: MockupSummary) => boolean }[] = [
  { id: "review", label: "To review", match: (m) => (m.state === "ready" && !m.approved) || m.state === "needs_fix" },
  { id: "approved", label: "Approved", match: (m) => m.state === "ready" && m.approved },
  { id: "needs_fix", label: "Needs a fix", match: (m) => m.state === "needs_fix" },
  { id: "excluded", label: "Excluded", match: (m) => m.state === "excluded" },
  { id: "preparing", label: "Preparing", match: (m) => m.state === "preparing" },
  { id: "failed", label: "Failed", match: (m) => m.state === "failed" },
  { id: "new", label: "Not prepared", match: (m) => m.state === "new" },
  { id: "all", label: "All prepared", match: (m) => m.state !== "new" },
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
  const [next, setNext] = useState(20);
  const { pending, error, run } = useAction();
  const { mockups, counts } = library;
  const current = TABS.find((t) => t.id === tab)!;
  const shown = mockups.filter(current.match);
  const preparing = counts.preparing ?? 0;

  const choose = (key: string) => {
    setTab(key);
    router.replace(`/library?tab=${key}`, { scroll: false });
  };

  return (
    <main className="mx-auto flex max-w-7xl flex-col gap-6 p-6">
      <AutoRefresh active={preparing > 0} />
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold">Mockup library</h1>
          <p className="text-sm text-muted">
            {counts.all ?? 0} mockups · {counts.ready ?? 0} Ready ({counts.approved ?? 0} approved) ·{" "}
            {counts.needs_fix ?? 0} need a fix · {counts.excluded ?? 0} excluded · {counts.new ?? 0} not prepared
            {preparing > 0 && ` · ${preparing} preparing`}
          </p>
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <NumberField
            aria-label="How many to prepare"
            className="w-28"
            minValue={1}
            maxValue={500}
            value={next}
            onChange={(v) => setNext(v ?? 1)}
          >
            <Label className="text-xs">Prepare next</Label>
            <NumberField.Group>
              <NumberField.Input />
            </NumberField.Group>
          </NumberField>
          <Button
            variant="secondary"
            isDisabled={!counts.new}
            isPending={pending}
            onPress={() => run(() => prepareNext(next))}
          >
            Prepare
          </Button>
          <Button variant="outline" isPending={pending} onPress={() => run(syncDrive)}>
            Sync with Drive
          </Button>
          <Switch isSelected={autoPrepare} onChange={(on) => run(() => setAutoPrepare(on))}>
            <Switch.Content>
              <Switch.Control>
                <Switch.Thumb />
              </Switch.Control>
              <span className="text-sm">Auto-prepare new files</span>
            </Switch.Content>
          </Switch>
        </div>
      </header>
      {error && <p className="text-sm text-danger">{error}</p>}

      <Tabs selectedKey={tab} onSelectionChange={(k) => choose(String(k))} variant="secondary" align="start">
        <Tabs.ListContainer>
          <Tabs.List aria-label="Filter by state">
            {TABS.map((t) => (
              <Tabs.Tab key={t.id} id={t.id} className="whitespace-nowrap">
                {t.label} ({mockups.filter(t.match).length})
                <Tabs.Indicator />
              </Tabs.Tab>
            ))}
          </Tabs.List>
        </Tabs.ListContainer>
      </Tabs>

      {shown.length === 0 && <p className="text-muted">Nothing here.</p>}
      {tab === "new" ? (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5 xl:grid-cols-6">
          {shown.map((m) => (
            <Card key={m.id} className="gap-2 overflow-hidden p-0">
              <Link href={`/library/${m.id}`} className="relative block aspect-[4/3] overflow-hidden bg-surface-secondary">
                {m.thumb ? (
                  // eslint-disable-next-line @next/next/no-img-element -- served by our own proxy, already sized
                  <img src={fileUrl(m, m.thumb)} alt="" className="absolute inset-0 h-full w-full object-cover" loading="lazy" />
                ) : (
                  <div className="flex h-full items-center justify-center text-xs text-muted">No picture yet</div>
                )}
              </Link>
              <div className="flex items-center justify-between gap-2 px-3 pb-3">
                <span className="truncate text-xs" title={m.name}>
                  {m.name}
                </span>
                <Button size="sm" variant="secondary" isPending={pending} onPress={() => run(() => prepare(m.id))}>
                  Prepare
                </Button>
              </div>
            </Card>
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {shown.map((m) => (
            <MockupCard key={m.id} m={m} pending={pending} onApprove={() => run(() => approve(m.id))} />
          ))}
        </div>
      )}
    </main>
  );
}

function MockupCard({ m, pending, onApprove }: { m: MockupSummary; pending: boolean; onApprove: () => void }) {
  return (
    <Card className="gap-3 overflow-hidden p-0">
      <Link href={`/library/${m.id}`} className="relative block aspect-[4/3] overflow-hidden bg-surface-secondary">
        {m.thumb ? (
          // eslint-disable-next-line @next/next/no-img-element -- served by our own proxy, already sized
          <img src={fileUrl(m, m.thumb)} alt="" className="absolute inset-0 h-full w-full object-contain" loading="lazy" />
        ) : (
          <div className="flex h-full items-center justify-center text-sm text-muted">
            {m.state === "preparing" ? <Spinner size="sm" /> : "No preview"}
          </div>
        )}
      </Link>
      <Card.Header className="gap-2 px-4">
        <Link href={`/library/${m.id}`} className="truncate text-sm font-medium" title={m.name}>
          {m.name}
        </Link>
        <div className="flex flex-wrap items-center gap-1.5">
          <Chip size="sm" variant="soft" color={STATE_COLOR[m.state]}>
            {STATE_LABEL[m.state]}
          </Chip>
          {m.confidence !== null && m.state !== "preparing" && (
            <span className="text-xs text-muted">{Math.round(m.confidence * 100)}%</span>
          )}
          {m.fixed && (
            <Chip size="sm" variant="soft">
              Fixed
            </Chip>
          )}
          {m.excluded_by_admin && (
            <Chip size="sm" variant="soft">
              By hand
            </Chip>
          )}
        </div>
        {m.issues.length > 0 && (
          <p className="text-xs text-muted">
            {m.issues
              .map((i) => (BLOCKING.has(i) ? `${issueLabel(i)} (blocking)` : issueLabel(i)))
              .join(" · ")}
          </p>
        )}
        {m.state === "failed" && m.error && <p className="line-clamp-2 text-xs text-danger">{m.error}</p>}
      </Card.Header>
      <Card.Footer className="gap-2 px-4 pb-4">
        {m.state === "ready" && !m.approved && (
          <Button size="sm" isPending={pending} onPress={onApprove}>
            Approve
          </Button>
        )}
        {m.approved && (
          <Chip size="sm" color="success" variant="primary">
            Approved
          </Chip>
        )}
        {(m.state === "needs_fix" || m.state === "excluded") && (
          <Link href={`/library/${m.id}/fix`} className="text-sm text-accent">
            Open fixer
          </Link>
        )}
      </Card.Footer>
    </Card>
  );
}
