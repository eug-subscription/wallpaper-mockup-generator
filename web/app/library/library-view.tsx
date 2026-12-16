"use client";
import { ArrowsRotateRight } from "@gravity-ui/icons";
import {
  AlertDialog,
  Button,
  Card,
  Chip,
  Input,
  Label,
  NumberField,
  Popover,
  Spinner,
  Switch,
  Tabs,
  ToggleButton,
  ToggleButtonGroup,
  Tooltip,
} from "@heroui/react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { AutoRefresh } from "@/lib/auto-refresh";
import { KIND_LABEL, PREP_COST, fileName, kindOf, timeUntil, title, usedFor, type Kind } from "@/lib/display";
import { Hover } from "@/lib/hover";
import { BLOCKING, issueLabel } from "@/lib/issues";
import { settle } from "@/lib/settle";
import {
  fileUrl,
  type ActionResult,
  type Library,
  type LibraryGaps,
  type MockupSummary,
  type SyncAnswer,
} from "@/lib/types";
import { numberOr } from "@/lib/units";
import { approve, exclude, prepare, prepareMany, setAutoPrepare, syncDrive } from "./actions";
import { GapsView, shortCount } from "./gaps-view";

// The first four always show; the last two only while they hold something (or are open), so the others never move.
const TABS: { id: string; label: string; always?: boolean; match: (m: MockupSummary) => boolean }[] = [
  {
    id: "review",
    label: "To review",
    always: true,
    match: (m) => (m.state === "ready" && !m.approved) || m.state === "needs_fix",
  },
  { id: "approved", label: "Approved", always: true, match: (m) => m.state === "ready" && m.approved },
  { id: "excluded", label: "Excluded", always: true, match: (m) => m.state === "excluded" },
  { id: "new", label: "Not prepared", always: true, match: (m) => m.state === "new" },
  { id: "preparing", label: "Preparing", match: (m) => m.state === "preparing" },
  { id: "failed", label: "Failed", match: (m) => m.state === "failed" },
];

const KINDS: { id: "all" | Kind; label: string }[] = [
  { id: "all", label: "All" },
  { id: "murals", label: "Murals" },
  { id: "patterns", label: "Patterns" },
];

type Run = (fn: () => Promise<ActionResult>, then?: () => void) => void;

function useAction() {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const run: Run = (fn, then) =>
    start(async () => {
      const r = await settle(fn());
      setError(r.ok ? null : r.error);
      if (r.ok) then?.();
      router.refresh();
    });
  return { pending, error, setError, run };
}

function dollars(n: number): string {
  const d = n * PREP_COST;
  return d < 1 ? `$${d.toFixed(2)}` : `$${Math.round(d)}`;
}

function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}

// What a Drive check found, for the line under the title.
function syncText({ status, result: c }: SyncAnswer): string {
  if (status === "waiting") return "The Drive check is queued behind other jobs; it runs shortly.";
  if (status === "failed" || !c) return "The Drive check failed. It runs again within 15 minutes.";
  const found = [
    c.new && plural(c.new, "new photo"),
    c.changed && `${c.changed} changed`,
    c.renamed && `${c.renamed} renamed`,
    c.removed && `${c.removed} removed`,
  ].filter(Boolean);
  const queued = c.queued ? ` ${plural(c.queued, "photo")} queued to prepare.` : "";
  return `Drive checked just now: ${found.length ? found.join(", ") : "no changes"}.${queued}`;
}

export function LibraryView({
  library,
  gaps,
  autoPrepare,
  initialTab,
}: {
  library: Library;
  gaps: LibraryGaps;
  autoPrepare: boolean;
  initialTab: string;
}) {
  const router = useRouter();
  const [tab, setTab] = useState(
    initialTab === "gaps" || TABS.some((t) => t.id === initialTab) ? initialTab : "review",
  );
  const [kind, setKind] = useState<"all" | Kind>("all");
  const [next, setNext] = useState(20);
  const [checked, setChecked] = useState<string | null>(null);
  const [syncing, startSync] = useTransition();
  const { pending, error, setError, run } = useAction();
  const { mockups, counts } = library;
  const inKind = mockups.filter((m) => kind === "all" || usedFor(m.name, kind));
  const current = TABS.find((t) => t.id === tab);
  const shown = current ? inKind.filter(current.match) : [];
  const tabs = TABS.filter((t) => t.always || t.id === tab || inKind.some(t.match));
  const usable = mockups.filter((m) => m.selectable);
  const usableFor = (k: Kind) => usable.filter((m) => usedFor(m.name, k)).length;
  const universal = usable.filter((m) => kindOf(m.name) === "universal").length;
  const toPrepare = Math.min(next, shown.length);

  const choose = (key: string) => {
    setTab(key);
    router.replace(`/library?tab=${key}`, { scroll: false });
  };
  const sync = () =>
    startSync(async () => {
      const r = await settle(syncDrive());
      setError(r.ok ? null : r.error);
      if (r.ok) setChecked(syncText(r));
      router.refresh();
    });

  return (
    <main className="mx-auto flex w-full max-w-7xl flex-col gap-8 px-6 pt-10 pb-16">
      <AutoRefresh active={(counts.preparing ?? 0) > 0} />
      <header className="flex flex-wrap items-center justify-between gap-6">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight">Mockup library</h1>
          <p className="text-sm text-muted">
            {plural(usable.length, "approved room")} to choose from: {usableFor("murals")} for murals,{" "}
            {usableFor("patterns")} for patterns{universal > 0 && ` (${universal} for both)`}.{" "}
            {syncing ? "Checking Drive…" : (checked ?? "Drive is checked every 15 minutes.")}
          </p>
        </div>
        <div className="flex items-center gap-5">
          <AutoPrepare on={autoPrepare} unprepared={counts.new ?? 0} run={run} />
          <Tooltip>
            <Button
              variant="outline"
              aria-label="Sync with Drive"
              isPending={syncing}
              onPress={sync}
              className="max-sm:w-10 max-sm:px-0"
            >
              {/* an icon on phones, where the header is narrow; while it runs, the line under the title says so */}
              {syncing ? (
                <Spinner color="current" size="sm" className="sm:hidden" />
              ) : (
                <ArrowsRotateRight className="sm:hidden" />
              )}
              <span className="hidden sm:inline">Sync with Drive</span>
            </Button>
            <Tooltip.Content>Check Drive for new, changed and removed photos now</Tooltip.Content>
          </Tooltip>
        </div>
      </header>

      <div className="flex min-w-0 flex-col gap-6">
        <div className="flex min-w-0 flex-wrap items-center justify-between gap-4">
          <Tabs selectedKey={tab} onSelectionChange={(k) => choose(String(k))} className="min-w-0 max-w-full">
            <Tabs.ListContainer className="w-fit max-w-full overflow-x-auto">
              <Tabs.List aria-label="View">
                {tabs.map((t) => (
                  <Tabs.Tab key={t.id} id={t.id} className="gap-2 whitespace-nowrap">
                    {t.label}
                    <span className="text-xs tabular-nums opacity-60">{inKind.filter(t.match).length}</span>
                    <Tabs.Indicator />
                  </Tabs.Tab>
                ))}
                {/* not a state: what the approved rooms can't supply for a set of 10, counted in short needs */}
                <Tabs.Tab id="gaps" className="gap-2 whitespace-nowrap">
                  Gaps
                  <span className="text-xs tabular-nums opacity-60">{shortCount(gaps, kind)}</span>
                  <Tabs.Indicator />
                </Tabs.Tab>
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

        {(tab === "new" || tab === "failed") && shown.length > 0 && (
          <div className="flex flex-wrap items-end gap-3">
            <NumberField
              className="w-36"
              minValue={1}
              maxValue={shown.length}
              value={toPrepare}
              onChange={(v) => setNext(numberOr(v, 1))}
            >
              <Label>Photos to prepare</Label>
              <NumberField.Group>
                <NumberField.Input />
              </NumberField.Group>
            </NumberField>
            {/* the first ones shown, so the Murals or Patterns filter decides which */}
            <Button
              variant="secondary"
              isPending={pending}
              onPress={() => run(() => prepareMany(shown.slice(0, toPrepare).map((m) => m.id)))}
            >
              {tab === "failed" ? "Prepare again" : "Prepare"} · about {dollars(toPrepare)}
            </Button>
          </div>
        )}

        {tab === "gaps" ? (
          <GapsView
            gaps={gaps}
            kind={kind}
            show={(t, k) => {
              setKind(k);
              choose(t);
            }}
          />
        ) : shown.length === 0 ? (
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
                <MockupCard key={m.id} m={m} pending={pending} run={run} review={tab === "review"} />
              ),
            )}
          </div>
        )}
      </div>
    </main>
  );
}

// Switching it on also prepares every photo not prepared yet, at the next Drive check, so it asks first.
function AutoPrepare({ on, unprepared, run }: { on: boolean; unprepared: number; run: Run }) {
  const [asking, setAsking] = useState(false);
  return (
    <>
      <Switch
        isSelected={on}
        onChange={(v) => (v && unprepared > 0 ? setAsking(true) : run(() => setAutoPrepare(v)))}
      >
        <Switch.Content>
          <span className="text-sm">Auto-prepare new photos</span>
          <Switch.Control>
            <Switch.Thumb />
          </Switch.Control>
        </Switch.Content>
      </Switch>
      <AlertDialog.Backdrop isOpen={asking} onOpenChange={setAsking}>
        <AlertDialog.Container>
          <AlertDialog.Dialog className="sm:max-w-[420px]">
            <AlertDialog.Header>
              <AlertDialog.Icon status="warning" />
              <AlertDialog.Heading>Turn on auto-prepare?</AlertDialog.Heading>
            </AlertDialog.Header>
            <AlertDialog.Body>
              <p>
                It also prepares the {plural(unprepared, "photo")} not prepared yet, at the next Drive check (within 15
                minutes). That’s about {dollars(unprepared)} in AI calls.
              </p>
            </AlertDialog.Body>
            <AlertDialog.Footer>
              <Button slot="close" variant="tertiary">
                Cancel
              </Button>
              <Button slot="close" onPress={() => run(() => setAutoPrepare(true))}>
                Turn on
              </Button>
            </AlertDialog.Footer>
          </AlertDialog.Dialog>
        </AlertDialog.Container>
      </AlertDialog.Backdrop>
    </>
  );
}

function minutesSince(iso: string | null): string {
  const min = iso ? Math.floor((Date.now() - Date.parse(iso)) / 60000) : 0;
  return min > 0 ? ` · ${min} min` : "";
}

function Picture({ m }: { m: MockupSummary }) {
  const kind = kindOf(m.name);
  return (
    <Link href={`/library/${m.id}`} className="relative block aspect-[4/3] overflow-hidden bg-surface-secondary">
      {m.thumb ? (
        // eslint-disable-next-line @next/next/no-img-element -- served by our own proxy, already sized
        <img src={fileUrl(m, m.thumb)} alt="" className="absolute inset-0 h-full w-full object-cover" loading="lazy" />
      ) : (
        <div className="flex h-full items-center justify-center text-sm text-muted">No picture yet</div>
      )}
      {m.state === "preparing" && (
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-black/45 text-white">
          <Spinner size="sm" color="current" />
          {/* the time is counted on each refresh, so the server's and the browser's may differ by a minute */}
          <span className="px-4 text-center text-sm" suppressHydrationWarning>
            {m.job === "started"
              ? `Preparing${minutesSince(m.started_at)}`
              : m.job === "scheduled"
                ? `AI service unavailable, trying again ${timeUntil(m.retry_at)}`
                : "Waiting for a free worker"}
          </span>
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

// Under the title: why it failed, your reason for excluding it, what keeps it out of use (in red), or else why it
// needs a fix or was excluded. Notes such as "Ceiling out of frame" stay on the mockup's page.
function cardNote(m: MockupSummary): { text: string; danger?: boolean } | null {
  if (m.state === "failed") return m.error ? { text: m.error, danger: true } : null;
  if (m.excluded_by_admin) return m.exclude_reason ? { text: m.exclude_reason } : null;
  const blocking = m.issues.filter((i) => BLOCKING.has(i));
  if (blocking.length) return { text: blocking.map(issueLabel).join(" · "), danger: true };
  if (m.size_only) return { text: "Does the wallpaper look the right size? Open it to check." };
  if (m.state === "needs_fix" || m.state === "excluded")
    return m.issues.length ? { text: m.issues.map(issueLabel).join(" · ") } : null;
  return null;
}

function MockupCard({ m, pending, run, review }: { m: MockupSummary; pending: boolean; run: Run; review: boolean }) {
  const note = cardNote(m);
  const chips = m.state === "needs_fix" || m.fixed || m.excluded_by_admin;
  return (
    <Card className="gap-0 overflow-hidden p-0">
      <Picture m={m} />
      <div className="flex flex-1 flex-col gap-3 p-4">
        <div className="flex items-baseline justify-between gap-3">
          <Link href={`/library/${m.id}`} className="truncate font-medium" title={fileName(m.name)}>
            {title(m)}
          </Link>
          <span className="shrink-0 text-xs tabular-nums text-muted">#{m.id}</span>
        </div>
        {chips && (
          <div className="flex flex-wrap items-center gap-2">
            {m.state === "needs_fix" && (
              <Chip size="sm" variant="soft" color="warning">
                {m.size_only ? "Check the size" : "Needs a fix"}
              </Chip>
            )}
            {m.fixed && (
              <Hover label="Adjusted" tip="Its corners, brush or settings were changed by hand.">
                <Chip size="sm">Adjusted</Chip>
              </Hover>
            )}
            {m.excluded_by_admin && <Chip size="sm">Excluded by you</Chip>}
          </div>
        )}
        {note && (
          <p className={`line-clamp-2 text-xs ${note.danger ? "text-danger" : "text-muted"}`} title={note.text}>
            {note.text}
          </p>
        )}
        {review && (
          <div className="mt-auto flex gap-2 pt-1">
            {m.state === "ready" && (
              <Button size="sm" variant="secondary" isPending={pending} onPress={() => run(() => approve(m.id))}>
                Approve
              </Button>
            )}
            <ExcludeButton id={m.id} pending={pending} run={run} />
          </div>
        )}
      </div>
    </Card>
  );
}

// Exclude, with an optional reason, as on the mockup's page.
function ExcludeButton({ id, pending, run }: { id: number; pending: boolean; run: Run }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  return (
    <Popover isOpen={open} onOpenChange={setOpen}>
      <Button size="sm" variant="danger-soft">
        Exclude
      </Button>
      <Popover.Content placement="top" className="w-72 max-w-[calc(100vw-1.5rem)]">
        <Popover.Dialog aria-label="Exclude this room" className="p-3">
          <form
            className="grid gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              run(() => exclude(id, reason), () => setOpen(false));
            }}
          >
            <Popover.Heading className="text-sm font-medium">Exclude this room?</Popover.Heading>
            <Input
              aria-label="Reason for excluding"
              placeholder="Reason (optional)"
              variant="secondary"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              autoFocus
            />
            <Button type="submit" size="sm" variant="danger-soft" isPending={pending}>
              Exclude
            </Button>
          </form>
        </Popover.Dialog>
      </Popover.Content>
    </Popover>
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
