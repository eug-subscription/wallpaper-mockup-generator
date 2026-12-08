"use client";
import { Button, Chip, Input, Spinner, ToggleButton, ToggleButtonGroup } from "@heroui/react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { AutoRefresh } from "@/lib/auto-refresh";
import { BLOCKING, ISSUES, STATE_COLOR, STATE_LABEL, inchesText, issueLabel } from "@/lib/issues";
import { fileUrl, type ActionResult, type MockupDetail } from "@/lib/types";
import { approve, exclude, prepare, saveFix } from "../actions";

const VIEWS = [
  { id: "preview_pattern.jpg", label: "Pattern", full: "render_pattern.jpg" },
  { id: "preview_mural.jpg", label: "Mural", full: "render_mural.jpg" },
  { id: "preview_checker.jpg", label: "Checkerboard" },
  { id: "preview_plate.jpg", label: "Plate" },
  { id: "preview_original.jpg", label: "Original" },
];

type Review = { kind: string; design: string; qa_ok: boolean; qa: string[] };

function num(v: unknown): number | null {
  return typeof v === "number" ? v : null;
}

export function DetailView({ m }: { m: MockupDetail }) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const views = VIEWS.filter((v) => m.files.includes(v.id));
  const [view, setView] = useState(views[0]?.id ?? "preview_original.jpg");
  const run = (fn: () => Promise<ActionResult>) =>
    start(async () => {
      const r = await fn();
      setError(r.ok ? null : r.error);
      router.refresh();
    });

  const metrics = m.metrics;
  const cleared = (metrics.issues_cleared as string[] | undefined) ?? [];
  const area = metrics.area_in as number[] | undefined;
  const review = (metrics.review as Review[] | undefined) ?? [];
  const full = VIEWS.find((v) => v.id === view)?.full;
  const busy = m.state === "preparing";

  return (
    <main className="mx-auto flex max-w-7xl flex-col gap-6 p-6">
      <AutoRefresh active={busy} />
      <div className="flex flex-col gap-2">
        <Link href="/library" className="text-sm text-accent">
          ← Library
        </Link>
        <h1 className="text-xl font-semibold break-all">{m.name}</h1>
        <div className="flex flex-wrap items-center gap-2">
          <Chip variant="soft" color={STATE_COLOR[m.state]}>
            {busy && <Spinner size="sm" color="current" />}
            {STATE_LABEL[m.state]}
            {busy && m.job === "queued" && " (queued)"}
          </Chip>
          {m.confidence !== null && !busy && (
            <span className="text-sm text-muted">Confidence {Math.round(m.confidence * 100)}%</span>
          )}
          {m.approved && (
            <Chip color="success" variant="primary">
              Approved{m.approved_by ? ` by ${m.approved_by}` : ""}
            </Chip>
          )}
          {!m.in_drive && <Chip color="danger">No longer in Drive</Chip>}
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <section className="flex flex-col gap-3">
          {views.length > 1 && (
            <ToggleButtonGroup
              selectionMode="single"
              disallowEmptySelection
              selectedKeys={[view]}
              onSelectionChange={(keys) => setView(String([...keys][0]))}
              size="sm"
            >
              {views.map((v, i) => (
                <ToggleButton key={v.id} id={v.id}>
                  {i > 0 && <ToggleButtonGroup.Separator />}
                  {v.label}
                </ToggleButton>
              ))}
            </ToggleButtonGroup>
          )}
          {full && m.files.includes(full) && (
            <a href={fileUrl(m, full)} target="_blank" rel="noreferrer" className="text-sm text-accent">
              Open at full size ↗
            </a>
          )}
          {m.files.length > 0 ? (
            // eslint-disable-next-line @next/next/no-img-element -- served by our own proxy, already sized
            <img
              src={fileUrl(m, m.files.includes(view) ? view : (m.thumb ?? "preview_original.jpg"))}
              alt={m.name}
              className="w-full rounded-lg bg-surface-secondary object-contain"
            />
          ) : (
            <div className="flex aspect-[4/3] items-center justify-center rounded-lg bg-surface-secondary text-muted">
              {busy ? <Spinner /> : "Not prepared yet"}
            </div>
          )}
        </section>

        <aside className="flex flex-col gap-5">
          <div className="flex flex-col gap-2">
            {m.state === "ready" && !m.approved && (
              <Button isPending={pending} onPress={() => run(() => approve(m.id))}>
                Approve
              </Button>
            )}
            {m.files.includes("preview_plate.jpg") && !busy && (
              <Button variant="secondary" onPress={() => router.push(`/library/${m.id}/fix`)}>
                Open fixer
              </Button>
            )}
            <Button variant="outline" isDisabled={busy} isPending={pending} onPress={() => run(() => prepare(m.id))}>
              {m.state === "new" ? "Prepare" : "Prepare again"}
            </Button>
            {m.fix && !busy && (
              <Button variant="ghost" isPending={pending} onPress={() => run(() => saveFix(m.id, { reset: true }))}>
                Remove my fixes
              </Button>
            )}
            {m.state !== "excluded" && !busy && (
              <div className="flex gap-2">
                <Input
                  aria-label="Reason for excluding"
                  placeholder="Reason (optional)"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  className="flex-1"
                />
                <Button variant="danger-soft" isPending={pending} onPress={() => run(() => exclude(m.id, reason))}>
                  Exclude
                </Button>
              </div>
            )}
            {error && <p className="text-sm text-danger">{error}</p>}
          </div>

          {m.state === "failed" && m.error && (
            <section className="flex flex-col gap-1">
              <h2 className="text-sm font-semibold">Last preparation failed</h2>
              <p className="text-sm break-words text-danger">{m.error}</p>
            </section>
          )}
          {m.excluded_by && (
            <p className="text-sm text-muted">
              Excluded by {m.excluded_by}
              {m.exclude_reason ? `: ${m.exclude_reason}` : ""}
            </p>
          )}

          <section className="flex flex-col gap-2">
            <h2 className="text-sm font-semibold">Issues</h2>
            {m.issues.length === 0 && <p className="text-sm text-muted">None.</p>}
            <ul className="flex flex-col gap-2">
              {m.issues.map((code) => (
                <li key={code} className="text-sm">
                  <span className="font-medium">{issueLabel(code)}</span>
                  {BLOCKING.has(code) && <span className="text-warning"> · blocks Ready</span>}
                  {ISSUES[code] && <p className="text-muted">{ISSUES[code].detail}</p>}
                  {ISSUES[code]?.fix && <p className="text-muted">Fix: {ISSUES[code].fix}</p>}
                </li>
              ))}
            </ul>
            {cleared.length > 0 && (
              <p className="text-sm text-muted">Resolved by your fix: {cleared.map(issueLabel).join(", ")}.</p>
            )}
            {m.fixed_by && (
              <p className="text-xs text-muted">
                Fixed by {m.fixed_by}
                {m.fixed_at ? ` on ${new Date(m.fixed_at).toLocaleString("en-GB")}` : ""}
              </p>
            )}
          </section>

          {review.length > 0 && (
            <section className="flex flex-col gap-1 text-sm">
              <h2 className="font-semibold">Review designs</h2>
              {review.map((r) => (
                <p key={r.kind} className="break-all">
                  <span className="capitalize">{r.kind}</span>: {r.design}
                  {r.qa_ok ? (
                    <span className="text-success"> · QA passed</span>
                  ) : (
                    <span className="text-danger"> · QA failed ({r.qa.join(", ")})</span>
                  )}
                </p>
              ))}
            </section>
          )}

          <section className="flex flex-col gap-1 text-sm">
            <h2 className="font-semibold">Facts</h2>
            {area && (
              <p>
                Wallpaper area: {Math.round(area[2] - area[0])} × {Math.round(area[3] - area[1])} in (
                {Math.round((area[2] - area[0]) * 2.54)} × {Math.round((area[3] - area[1]) * 2.54)} cm)
              </p>
            )}
            {m.ceiling_in && <p>Ceiling: {inchesText(m.ceiling_in)}</p>}
            {num(metrics.planes) !== null && <p>Walls: {String(metrics.planes)}</p>}
            {typeof metrics.scale_source === "string" && <p>Scale from: {metrics.scale_source}</p>}
            {m.plate_kind && <p>Plate: {m.plate_kind}</p>}
            {typeof metrics.matte === "string" && <p>Wall mask: {metrics.matte === "key" ? "AI key colour" : "colour (fallback)"}</p>}
            {typeof m.descriptor.room_type === "string" && <p>Room: {m.descriptor.room_type.replaceAll("_", " ")}</p>}
            {typeof m.descriptor.paper_on === "string" && <p>Paper on: {m.descriptor.paper_on}</p>}
            {m.width && m.height && (
              <p className="text-muted">
                Original {m.width} × {m.height} px
                {m.plate_size ? ` · plate ${m.plate_size[0]} × ${m.plate_size[1]} px` : ""} · template v
                {m.template_version ?? "–"}
              </p>
            )}
          </section>
        </aside>
      </div>
    </main>
  );
}
