"use client";
import { ChevronLeft, ChevronRight } from "@gravity-ui/icons";
import { Breadcrumbs, Button, Card, Chip, Input, Kbd, Spinner, Tabs, Tooltip } from "@heroui/react";
import { useRouter } from "next/navigation";
import { useEffect, useState, useTransition, type ReactNode } from "react";
import { AutoRefresh } from "@/lib/auto-refresh";
import { KIND_LABEL, PREP_COST, TIME_ZONE, fileName, kindOf, timeUntil, title } from "@/lib/display";
import { BLOCKING, STATE_COLOR, STATE_LABEL, inchesText, issueHelp, issueLabel } from "@/lib/issues";
import type { Place } from "@/lib/library-tabs";
import { settle } from "@/lib/settle";
import { useTab } from "@/lib/tab";
import { fileUrl, type ActionResult, type MockupDetail } from "@/lib/types";
import { approve, exclude, newPlate, prepare, roomLooksRight, saveFix, sizeLooksRight } from "../actions";

const VIEWS = [
  { id: "preview_pattern.jpg", label: "Pattern", full: "render_pattern.jpg" },
  { id: "preview_mural.jpg", label: "Mural", full: "render_mural.jpg" },
  { id: "preview_checker.jpg", label: "Checkerboard" },
  { id: "preview_plate.jpg", label: "Blank wall" },
  { id: "preview_original.jpg", label: "Original photo" },
];

// Pattern or Mural, whichever was looked at last: the next mockup opens on it too. The other pictures are for checking
// one room, so they aren't carried over. Only ever set in the browser.
let lastDesign: string | null = null;

const SIZE_FROM: Record<string, string> = {
  ceiling: "ceiling height",
  estimate: "the AI’s estimate",
  corners: "corners set by hand",
};
const BLANK_WALL: Record<string, string> = {
  clean: "old wallpaper removed by AI",
  upscaled: "already plain in the photo",
  original: "original photo, unchanged",
};

type Review = { kind: string; design: string; qa_ok: boolean; qa: string[] };

function num(v: unknown): number | null {
  return typeof v === "number" ? v : null;
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <dt className="text-muted">{label}</dt>
      <dd className="tabular-nums">{children}</dd>
    </>
  );
}

function IssueHelp({ code, plateKind }: { code: string; plateKind: string | null }) {
  const help = issueHelp(code, plateKind);
  if (!help) return null;
  return (
    <>
      <span className="text-muted">{help.detail}</span>
      {help.fix && <span className="text-muted">Fix: {help.fix}</span>}
    </>
  );
}

function Step({ label, k, to, children }: { label: string; k: string; to: (() => void) | null; children: ReactNode }) {
  return (
    <Tooltip>
      <Button isIconOnly size="sm" variant="tertiary" aria-label={label} isDisabled={!to} onPress={() => to?.()}>
        {children}
      </Button>
      <Tooltip.Content className="flex items-center gap-2">
        {label}
        <Kbd>
          <Kbd.Content>{k}</Kbd.Content>
        </Kbd>
      </Tooltip.Content>
    </Tooltip>
  );
}

// "To review: 3 of 12"; once this one has left the list, how many are in it.
function placeText({ tab, label, position, total }: Place): string {
  if (position !== null) return `${label}: ${position} of ${total}`;
  return `${label}: ${tab === "review" ? `${total || "none"} left` : total}`;
}

// `place`: where it stands in the library list it was opened from, for Previous and Next (also ← and →).
export function DetailView({ m, place }: { m: MockupDetail; place: Place }) {
  const router = useRouter();
  const tab = useTab();
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const views = VIEWS.filter((v) => m.files.includes(v.id));
  const [view, setView] = useState(
    () => (views.find((v) => v.id === lastDesign) ?? views[0])?.id ?? "preview_original.jpg",
  );
  const look = (id: string) => {
    setView(id);
    if (VIEWS.some((v) => v.id === id && v.full)) lastDesign = id;
  };
  const run = (fn: () => Promise<ActionResult>, then?: (() => void) | null) =>
    start(async () => {
      const r = await settle(fn());
      setError(r.ok ? null : r.error);
      if (r.ok && then) then();
      else if (r.ok || !r.stale) router.refresh();
    });
  const step = (id: number | null) => (id === null ? null : () => router.push(`/library/${id}${place.search}`));
  const prev = step(place.prev);
  const next = step(place.next);
  // Approve and Exclude move on to the next one to review; after the last one the page stays, saying none are left.
  const decided = place.tab === "review" ? next : null;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      // a focused tab moves by arrows too, and so does the cursor in a text field
      if (e.metaKey || e.ctrlKey || e.altKey || e.shiftKey || t.closest("input, textarea, [role=tablist]")) return;
      if (e.key === "ArrowLeft") prev?.();
      else if (e.key === "ArrowRight") next?.();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const metrics = m.metrics;
  const cleared = (metrics.issues_cleared as string[] | undefined) ?? [];
  const area = metrics.area_in as number[] | undefined;
  const review = (metrics.review as Review[] | undefined) ?? [];
  const full = VIEWS.find((v) => v.id === view)?.full;
  const busy = m.state === "preparing";
  const sharp = metrics.sharp_edges === true; // not on rooms prepared before crisp edges were the default
  const masked = metrics.matte !== "colour"; // the fallback mask has one kind of edge only
  // a room prepared before the AI copy's stretch was measured may need a new wall mask, once
  const upToDate = "plate_stretch" in metrics;
  const kind = kindOf(m.name);
  const room = typeof m.descriptor.room_type === "string" ? m.descriptor.room_type : null;
  const name = title({ name: m.name, room });

  return (
    <main className="mx-auto flex w-full max-w-7xl flex-col gap-8 px-6 pt-8 pb-16">
      <AutoRefresh active={busy} />
      <header className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
          <Breadcrumbs>
            <Breadcrumbs.Item href={`/library${place.search}`}>Library</Breadcrumbs.Item>
            <Breadcrumbs.Item>
              {name} #{m.id}
            </Breadcrumbs.Item>
          </Breadcrumbs>
          <nav aria-label="Mockups in this list" className="flex items-center gap-3">
            <span className="text-sm tabular-nums text-muted">{placeText(place)}</span>
            <div className="flex gap-1">
              <Step label="Previous" k="←" to={prev}>
                <ChevronLeft />
              </Step>
              <Step label="Next" k="→" to={next}>
                <ChevronRight />
              </Step>
            </div>
          </nav>
        </div>
        <div className="flex flex-col gap-2">
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <h1 className="text-2xl font-semibold tracking-tight">{name}</h1>
            <span className="text-sm tabular-nums text-muted">#{m.id}</span>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {m.approved ? (
              <Chip variant="soft" color="success">
                Approved{m.approved_by ? ` by ${m.approved_by}` : ""}
              </Chip>
            ) : (
              <Chip variant="soft" color={STATE_COLOR[m.state]}>
                {busy && <Spinner size="sm" color="current" />}
                {m.size_only ? "Check the size" : STATE_LABEL[m.state]}
                {busy && m.job === "queued" && " (queued)"}
              </Chip>
            )}
            {kind && (
              <Chip>{kind === "universal" ? "For murals and patterns" : `For ${KIND_LABEL[kind].toLowerCase()}s`}</Chip>
            )}
            {!m.in_drive && (
              <Chip variant="soft" color="danger">
                No longer in Drive
              </Chip>
            )}
            {m.confidence !== null && !busy && (
              <span className="text-sm tabular-nums text-muted">Confidence {Math.round(m.confidence * 100)}%</span>
            )}
          </div>
          <p className="text-xs break-all text-muted">{fileName(m.name)}</p>
          {busy && m.job === "scheduled" && (
            <p className="text-sm text-muted" suppressHydrationWarning>
              The AI service is temporarily unavailable. Trying again {timeUntil(m.retry_at)}.
            </p>
          )}
        </div>
      </header>

      <div className="grid items-start gap-8 lg:grid-cols-[minmax(0,1fr)_360px]">
        <section className="flex min-w-0 flex-col gap-4">
          <div className="flex min-w-0 flex-wrap items-center justify-between gap-3">
            {views.length > 1 ? (
              <Tabs selectedKey={view} onSelectionChange={(k) => look(String(k))} className="min-w-0 max-w-full">
                <Tabs.ListContainer className="w-fit max-w-full overflow-x-auto">
                  <Tabs.List aria-label="View">
                    {views.map((v) => (
                      <Tabs.Tab key={v.id} id={v.id} className="whitespace-nowrap">
                        {v.label}
                        <Tabs.Indicator />
                      </Tabs.Tab>
                    ))}
                  </Tabs.List>
                </Tabs.ListContainer>
              </Tabs>
            ) : (
              <span />
            )}
            {full && m.files.includes(full) && (
              <a href={fileUrl(m, full)} target="_blank" rel="noreferrer" className="text-sm text-accent">
                Open at full size ↗
              </a>
            )}
          </div>
          {m.files.length > 0 ? (
            // eslint-disable-next-line @next/next/no-img-element -- served by our own proxy, already sized
            <img
              src={fileUrl(m, m.files.includes(view) ? view : (m.thumb ?? "preview_original.jpg"))}
              alt={name}
              className="w-full rounded-3xl bg-surface-secondary object-contain"
            />
          ) : (
            <div className="flex aspect-[4/3] items-center justify-center rounded-3xl bg-surface-secondary text-muted">
              {busy ? <Spinner /> : "Not prepared yet"}
            </div>
          )}
        </section>

        <aside className="flex flex-col gap-4">
          {m.room_check && (
            <Card>
              <Card.Header>
                <Card.Title>Is the room still the same?</Card.Title>
                <Card.Description>
                  Compare Blank wall with Original photo. Leaves, rugs and other fine textures may look slightly
                  different. Nothing should be added, missing or moved.
                </Card.Description>
              </Card.Header>
              <Card.Content className="gap-2">
                <Button fullWidth isPending={pending} onPress={() => run(() => roomLooksRight(tab, m.id))}>
                  Room looks right
                </Button>
                <p className="text-xs text-muted">If it doesn’t, press Redo blank wall or exclude the room.</p>
              </Card.Content>
            </Card>
          )}
          {m.size_only && (
            <Card>
              <Card.Header>
                <Card.Title>Does the wallpaper look the right size?</Card.Title>
                <Card.Description>
                  The app had to estimate how big this wall is. Compare the wallpaper with the furniture in the picture.
                </Card.Description>
              </Card.Header>
              <Card.Content className="gap-2">
                <Button fullWidth isPending={pending} onPress={() => run(() => sizeLooksRight(tab, m.id))}>
                  Size looks right
                </Button>
                <p className="text-xs text-muted">If it doesn’t, exclude the room or set the corners in the fixer.</p>
              </Card.Content>
            </Card>
          )}
          <Card>
            <Card.Content className="gap-2">
              {m.state === "ready" && !m.approved && (
                <Button fullWidth isPending={pending} onPress={() => run(() => approve(tab, m.id), decided)}>
                  Approve
                </Button>
              )}
              {m.files.includes("preview_plate.jpg") && !busy && (
                <Button fullWidth variant="secondary" onPress={() => router.push(`/library/${m.id}/fix${place.search}`)}>
                  Open fixer
                </Button>
              )}
              <Button
                fullWidth
                variant="outline"
                isDisabled={busy}
                isPending={pending}
                onPress={() => run(() => prepare(tab, m.id))}
              >
                {m.state === "new" ? "Prepare" : "Prepare again"}
              </Button>
              {(m.plate_kind === "clean" || m.issues.includes("plate_changed_room")) && !m.approved && !busy && (
                <Button fullWidth variant="outline" isPending={pending} onPress={() => run(() => newPlate(tab, m.id))}>
                  Redo blank wall · about ${PREP_COST.toFixed(2)}
                </Button>
              )}
              {m.plate_kind === "clean" && !m.approved && !busy && (
                <p className="text-xs text-muted">
                  Prepare again repeats the checks on the same blank wall. Redo blank wall has the AI remove the old
                  wallpaper again: use it if the Blank wall picture looks wrong.
                </p>
              )}
              {m.files.includes("preview_plate.jpg") && masked && !m.approved && !busy && (
                <>
                  <Button
                    fullWidth
                    variant="outline"
                    isPending={pending}
                    onPress={() => run(() => saveFix(tab, m.id, { soft_edges: sharp }))}
                  >
                    {sharp ? "Soften edges" : "Sharpen edges"}
                    {upToDate && " · free"}
                  </Button>
                  <p className="text-xs text-muted">
                    {sharp
                      ? "Use it if a straight edge, such as the ceiling line, looks wavy."
                      : "Use it if the wallpaper looks blurred round furniture or along the wall’s edges."}
                  </p>
                </>
              )}
              {m.fix && !busy && (
                <Button
                  fullWidth
                  variant="ghost"
                  isPending={pending}
                  onPress={() => run(() => saveFix(tab, m.id, { reset: true }))}
                >
                  Remove my fixes
                </Button>
              )}
              {m.state !== "excluded" && !busy && (
                <div className="mt-2 flex gap-2">
                  <Input
                    aria-label="Reason for excluding"
                    placeholder="Reason (optional)"
                    variant="secondary"
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                    className="min-w-0 flex-1"
                  />
                  <Button variant="danger-soft" isPending={pending} onPress={() => run(() => exclude(tab, m.id, reason), decided)}>
                    Exclude
                  </Button>
                </div>
              )}
              {error && <p className="text-sm text-danger">{error}</p>}
            </Card.Content>
          </Card>

          {m.stopped && !busy && (
            <Card>
              <Card.Header>
                <Card.Title>{m.state === "new" ? "Not prepared" : "Not prepared again"}</Card.Title>
                <Card.Description>
                  It was stopped before anything changed, as {m.stopped}.{" "}
                  {m.state !== "new" && "The room is as it was before."}
                </Card.Description>
              </Card.Header>
            </Card>
          )}
          {m.state === "failed" && m.error && (
            <Card>
              <Card.Header>
                <Card.Title>Last preparation failed</Card.Title>
                <Card.Description className="break-words text-danger">{m.error}</Card.Description>
              </Card.Header>
            </Card>
          )}
          {m.excluded_by && (
            <Card>
              <Card.Header>
                <Card.Title>Excluded by {m.excluded_by}</Card.Title>
                {m.exclude_reason && <Card.Description>{m.exclude_reason}</Card.Description>}
              </Card.Header>
            </Card>
          )}

          <Card>
            <Card.Header>
              <Card.Title>Issues</Card.Title>
              {m.issues.length === 0 && <Card.Description>None.</Card.Description>}
            </Card.Header>
            {m.issues.length > 0 && (
              <Card.Content>
                <ul className="flex flex-col gap-3">
                  {m.issues.map((code) => (
                    <li key={code} className="flex flex-col gap-0.5 text-sm">
                      <span className="flex items-center gap-2 font-medium">
                        {issueLabel(code)}
                        {BLOCKING.has(code) && (
                          <Chip size="sm" variant="soft" color="warning">
                            Must be fixed
                          </Chip>
                        )}
                      </span>
                      <IssueHelp code={code} plateKind={m.plate_kind} />
                    </li>
                  ))}
                </ul>
              </Card.Content>
            )}
            {(cleared.length > 0 || m.fixed_by) && (
              <Card.Footer className="flex-col items-start gap-1 text-xs text-muted">
                {cleared.length > 0 && <p>Settled by hand: {cleared.map(issueLabel).join(", ")}.</p>}
                {m.fixed_by && (
                  <p>
                    Last changed by {m.fixed_by}
                    {m.fixed_at ? ` on ${new Date(m.fixed_at).toLocaleString("en-GB", { timeZone: TIME_ZONE })}` : ""}
                  </p>
                )}
              </Card.Footer>
            )}
          </Card>

          {review.length > 0 && (
            <Card>
              <Card.Header>
                <Card.Title>Review designs</Card.Title>
              </Card.Header>
              <Card.Content>
                <ul className="flex flex-col gap-3">
                  {review.map((r) => (
                    <li key={r.kind} className="flex flex-col gap-1 text-sm">
                      <span className="flex items-center justify-between gap-2">
                        <span className="text-muted capitalize">{r.kind}</span>
                        <Chip size="sm" variant="soft" color={r.qa_ok ? "success" : "danger"}>
                          {r.qa_ok ? "QA passed" : "QA failed"}
                        </Chip>
                      </span>
                      <span className="break-all">{r.design}</span>
                      {!r.qa_ok && <span className="text-xs text-danger">{r.qa.join(", ")}</span>}
                    </li>
                  ))}
                </ul>
              </Card.Content>
            </Card>
          )}

          <Card>
            <Card.Header>
              <Card.Title>Facts</Card.Title>
            </Card.Header>
            <Card.Content>
              <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-2 text-sm">
                {area && (
                  <Fact label="Wallpaper area">
                    {Math.round(area[2] - area[0])} × {Math.round(area[3] - area[1])} in (
                    {Math.round((area[2] - area[0]) * 2.54)} × {Math.round((area[3] - area[1]) * 2.54)} cm)
                  </Fact>
                )}
                {m.ceiling_in && <Fact label="Ceiling">{inchesText(m.ceiling_in)}</Fact>}
                {num(metrics.planes) !== null && <Fact label="Walls">{String(metrics.planes)}</Fact>}
                {typeof metrics.scale_source === "string" && (
                  <Fact label="Size from">{SIZE_FROM[metrics.scale_source] ?? metrics.scale_source}</Fact>
                )}
                {m.plate_kind && <Fact label="Blank wall">{BLANK_WALL[m.plate_kind] ?? m.plate_kind}</Fact>}
                {typeof metrics.matte === "string" && (
                  <Fact label="Wall found by">{metrics.matte === "key" ? "AI" : "backup method"}</Fact>
                )}
                {typeof m.descriptor.paper_on === "string" && <Fact label="Wallpaper on">{m.descriptor.paper_on}</Fact>}
              </dl>
            </Card.Content>
            {m.width && m.height && (
              <Card.Footer className="text-xs tabular-nums text-muted">
                Original {m.width} × {m.height} px
                {m.plate_size ? ` · prepared ${m.plate_size[0]} × ${m.plate_size[1]} px` : ""} · template v
                {m.template_version ?? "–"}
              </Card.Footer>
            )}
          </Card>
        </aside>
      </div>
    </main>
  );
}
