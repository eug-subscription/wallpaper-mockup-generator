"use client";
import { ChartTooltip, KPIGroup, Segment, Widget } from "@heroui-pro/react";
import { BarChart } from "@heroui-pro/react/bar-chart";
import { KPI } from "@heroui-pro/react/kpi";
import { Button, Drawer } from "@heroui/react";
import { useRouter } from "next/navigation";
import { type ReactNode, useState } from "react";
import { TIME_ZONE } from "@/lib/display";
import { Hover } from "@/lib/hover";
import { COST_PERIODS, type CostPeriod, type CostProvider, type CostPurpose, type Costs } from "@/lib/types";

const PROVIDERS: { key: CostProvider; label: string; color: string; use: string }[] = [
  {
    key: "kie",
    label: "kie.ai",
    color: "var(--cost-kie)",
    use:
      "Nano Banana removes the old wallpaper from each room photo, sharpens it and marks the wall. " +
      "Gemini describes rooms and designs, and rates the rooms for each design.",
  },
  {
    key: "fal",
    label: "fal.ai",
    color: "var(--cost-fal)",
    use:
      "SAM 3 finds the walls, floor, ceiling and the things in front of them in each room photo " +
      "(about 11 calls a mockup), and people and pets for the crops.",
  },
];

const PURPOSE_LABEL: Record<CostPurpose, string> = {
  prepare: "Preparing mockups",
  product: "Products",
  other: "Other",
  estimate: "Estimated",
};

const PURPOSE_TIP: Record<CostPurpose, string> = {
  prepare: "Room photos made ready for the library: old wallpaper removed, the wall marked, the room described.",
  product: "Describing each new design and choosing its 10 rooms.",
  other: "Rooms chosen outside a product, for tests.",
  estimate: "Estimated once from the AI results the app had kept, at list prices: each one was a paid call.",
};

// en-US so dollars read "$9.94" (en-GB writes "US$9.94"); dates stay British
const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const usdSmall = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumSignificantDigits: 2 });
// a price per call keeps its third decimal: $0.045, $0.005
const usdEach = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 2,
  maximumFractionDigits: 4,
});
const usdTick = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 0,
  maximumFractionDigits: 2,
});
const count = new Intl.NumberFormat("en-GB");

// Small unit costs keep two significant digits ($0.0015), so they don't all round to $0.00.
function money(v: number): string {
  return v !== 0 && Math.abs(v) < 0.01 ? usdSmall.format(v) : usd.format(v);
}

function plural(n: number, word: string): string {
  return `${count.format(n)} ${word}${n === 1 ? "" : "s"}`;
}

function day(iso: string, opts: Intl.DateTimeFormatOptions): string {
  return new Date(`${iso}T12:00:00`).toLocaleDateString("en-GB", opts);
}

type Props = { byPeriod: Record<CostPeriod, Costs>; initialPeriod: CostPeriod };

export function CostsView({ byPeriod, initialPeriod }: Props) {
  const router = useRouter();
  const [period, setPeriod] = useState(initialPeriod);
  const c = byPeriod[period];
  const calls = c.providers.kie.calls + c.providers.fal.calls;
  const choose = (p: CostPeriod) => {
    setPeriod(p);
    router.replace(`/costs?period=${p}`, { scroll: false });
  };

  return (
    <main className="mx-auto flex w-full max-w-7xl flex-col gap-8 px-6 pt-10 pb-16">
      <header className="flex flex-wrap items-center justify-between gap-6">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight">Costs</h1>
          <p className="text-sm text-muted">
            What this app spent on AI, recorded call by call. Other projects on the same accounts aren&apos;t counted.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Segment aria-label="Period" selectedKey={period} onSelectionChange={(k) => choose(k as CostPeriod)}>
            {COST_PERIODS.map(([p, label]) => (
              <Segment.Item key={p} id={p} className="max-sm:px-2.5">
                {/* "Last 30 days" is "30 days" on phones, so the four fit */}
                {p === "30d" ? (
                  <>
                    <span className="sm:hidden">30 days</span>
                    <span className="max-sm:hidden">{label}</span>
                  </>
                ) : (
                  label
                )}
              </Segment.Item>
            ))}
          </Segment>
          <Details c={c} period={period} />
        </div>
      </header>

      <KPIGroup className="max-md:flex-col">
        <Metric title="Total" value={c.total_usd} note={plural(calls, "call")} />
        {PROVIDERS.map((p) => (
          <Separated key={p.key}>
            <Metric
              title={
                <Hover label={`What ${p.label} is used for`} tip={p.use}>
                  <span className="underline decoration-dotted underline-offset-2">{p.label}</span>
                </Hover>
              }
              value={c.providers[p.key].usd}
              note={plural(c.providers[p.key].calls, "call")}
            />
          </Separated>
        ))}
        <Separated>
          {c.balance ? (
            <Metric
              title="kie.ai balance"
              value={c.balance.usd}
              note={
                <Hover
                  label="About the balance"
                  tip="Credits left on the kie.ai account. Other projects share it, so their use comes off it too."
                >
                  <span className="underline decoration-dotted underline-offset-2">
                    {count.format(Math.round(c.balance.credits))} credits, whole account
                  </span>
                </Hover>
              }
            />
          ) : (
            <KPI>
              <KPI.Header>
                <KPI.Title>kie.ai balance</KPI.Title>
              </KPI.Header>
              <KPI.Content>
                <span className="text-sm text-muted">Couldn&apos;t be read just now.</span>
              </KPI.Content>
            </KPI>
          )}
        </Separated>
      </KPIGroup>

      <Widget>
        <Widget.Header>
          <Widget.Title>Spend per {c.bucket}</Widget.Title>
          <Widget.Legend>
            {PROVIDERS.map((p) => (
              <Widget.LegendItem key={p.key} color={p.color}>
                {p.label}
              </Widget.LegendItem>
            ))}
          </Widget.Legend>
        </Widget.Header>
        <Widget.Content>
          {/* a new chart per period: Recharts would otherwise morph the bars from the last period's days */}
          <SpendChart key={period} c={c} />
        </Widget.Content>
      </Widget>

      <div className="grid gap-6 md:grid-cols-3">
        <Widget>
          <Widget.Header>
            <Widget.Title>What it went on</Widget.Title>
          </Widget.Header>
          <Widget.Content>
            <Rows>
              {c.purposes.map((p) => (
                <Row
                  key={p.purpose}
                  label={
                    <Hover label={`About ${PURPOSE_LABEL[p.purpose]}`} tip={PURPOSE_TIP[p.purpose]}>
                      <span className="underline decoration-dotted underline-offset-2">
                        {p.purpose === "estimate" && c.estimated
                          ? `Until ${day(c.estimated.until, { day: "numeric", month: "short" })}, estimated`
                          : PURPOSE_LABEL[p.purpose]}
                      </span>
                    </Hover>
                  }
                  note={plural(p.calls, "call")}
                  value={money(p.usd)}
                />
              ))}
            </Rows>
          </Widget.Content>
        </Widget>

        <Widget>
          <Widget.Header>
            <Widget.Title>Unit costs</Widget.Title>
          </Widget.Header>
          <Widget.Content>
            <Rows>
              <Row label="Per prepared mockup" value={unit(c.units.per_mockup)} />
              <Row label="Per product" value={unit(c.units.per_product)} />
              <Row
                label={
                  <Hover
                    label="About per saved image"
                    tip="All AI spend in the period, library included, divided by the images saved to Drive."
                  >
                    <span className="underline decoration-dotted underline-offset-2">Per saved image</span>
                  </Hover>
                }
                value={unit(c.units.per_image)}
              />
            </Rows>
            <p className="mt-4 text-xs text-muted">{measured(c)}</p>
          </Widget.Content>
        </Widget>

        <Widget>
          <Widget.Header>
            <Widget.Title>Activity</Widget.Title>
          </Widget.Header>
          <Widget.Content>
            <Rows>
              <Row label="Mockups prepared" value={count.format(c.activity.mockups_prepared)} />
              <Row label="Products made" value={count.format(c.activity.products)} />
              <Row label="Images saved to Drive" value={count.format(c.activity.images_saved)} />
            </Rows>
          </Widget.Content>
        </Widget>
      </div>
    </main>
  );
}

function Separated({ children }: { children: ReactNode }) {
  return (
    <>
      <KPIGroup.Separator className="max-md:mx-4 max-md:my-0 max-md:h-px max-md:w-auto" />
      {children}
    </>
  );
}

function Metric({ title, value, note }: { title: ReactNode; value: number; note: ReactNode }) {
  return (
    <KPI>
      <KPI.Header>
        <KPI.Title>{title}</KPI.Title>
      </KPI.Header>
      <KPI.Content>
        <KPI.Value style="currency" currency="USD" minimumFractionDigits={2} maximumFractionDigits={2} value={value} />
        <span className="col-span-full text-sm text-muted">{note}</span>
      </KPI.Content>
    </KPI>
  );
}

function Rows({ children }: { children: ReactNode }) {
  return <dl className="flex flex-col gap-3">{children}</dl>;
}

function Row({ label, note, value }: { label: ReactNode; note?: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-4 text-sm">
      <dt className="flex min-w-0 flex-wrap items-baseline gap-x-2">
        <span>{label}</span>
        {note && <span className="text-xs text-muted">{note}</span>}
      </dt>
      <dd className="font-medium tabular-nums">{value}</dd>
    </div>
  );
}

function unit(v: number | null): string {
  return v === null ? "–" : money(v);
}

function measured(c: Costs): string {
  // YYYY-MM-DD in the shop's time zone, as `since` is (the server drew it in UTC, the browser in its own)
  const today = new Date().toLocaleDateString("en-CA", { timeZone: TIME_ZONE });
  if (c.units.since === today && c.units.per_mockup === null && c.units.per_product === null)
    return "Measured from today: these fill in as mockups are prepared and products made.";
  return `Measured on calls recorded since ${day(c.units.since, { day: "numeric", month: "short" })}.`;
}

const SHORT_DATE: Intl.DateTimeFormatOptions = { day: "numeric", month: "short", year: "numeric" };
const LONG_MONTH: Intl.DateTimeFormatOptions = { month: "long", year: "numeric" };
const LONG_DAY: Intl.DateTimeFormatOptions = { weekday: "short", day: "numeric", month: "short" };

function SpendChart({ c }: { c: Costs }) {
  const monthly = c.bucket === "month";
  const tick = (iso: string) => day(iso, monthly ? { month: "short" } : { day: "numeric", month: "short" });
  return (
    <BarChart data={c.series} height={240}>
      <BarChart.Grid vertical={false} />
      <BarChart.XAxis dataKey="date" tickFormatter={tick} tickMargin={8} minTickGap={16} />
      <BarChart.YAxis tickFormatter={(v: number) => usdTick.format(v)} width={48} />
      {PROVIDERS.map((p, i) => (
        <BarChart.Bar
          key={p.key}
          dataKey={p.key}
          name={p.label}
          fill={p.color}
          stackId="spend"
          maxBarSize={28}
          radius={i === PROVIDERS.length - 1 ? [4, 4, 0, 0] : undefined}
        />
      ))}
      <BarChart.Tooltip
        content={({ active, label, payload }) => {
          if (!active || !payload?.length) return null;
          const total = payload.reduce((sum, e) => sum + Number(e.value ?? 0), 0);
          return (
            <ChartTooltip>
              <ChartTooltip.Header>{day(String(label), monthly ? LONG_MONTH : LONG_DAY)}</ChartTooltip.Header>
              {[...payload].reverse().map((e) => (
                <ChartTooltip.Item key={String(e.dataKey)}>
                  <ChartTooltip.Indicator color={e.color ?? String(e.fill ?? "")} />
                  <ChartTooltip.Label>{e.name}</ChartTooltip.Label>
                  <ChartTooltip.Value>{money(Number(e.value ?? 0))}</ChartTooltip.Value>
                </ChartTooltip.Item>
              ))}
              <div className="mt-1 flex items-center justify-between border-t border-separator pt-1.5 text-xs">
                <span className="font-medium text-muted">Total</span>
                <span className="font-semibold tabular-nums">{money(total)}</span>
              </div>
            </ChartTooltip>
          );
        }}
      />
    </BarChart>
  );
}

const PERIOD_LABEL = Object.fromEntries(COST_PERIODS) as Record<CostPeriod, string>;

// "nano-banana-2-1" -> "Nano Banana 2.1", "gemini-3-6-flash" -> "Gemini 3.6 Flash", "sam-3" -> "SAM 3"
function modelName(model: string): string {
  if (model === "sam-3") return "SAM 3";
  const words: string[] = [];
  for (const part of model.split("-")) {
    const last = words.at(-1);
    if (/^\d+$/.test(part) && last && /^\d+(\.\d+)*$/.test(last)) words[words.length - 1] = `${last}.${part}`;
    else words.push(part.charAt(0).toUpperCase() + part.slice(1));
  }
  return words.join(" ");
}

function Details({ c, period }: { c: Costs; period: CostPeriod }) {
  const since = day(c.recording_since, { day: "numeric", month: "short" });
  const range = `${day(c.first_day, { day: "numeric", month: "short" })} – ${day(c.last_day, SHORT_DATE)}`;
  return (
    <Drawer>
      <Button variant="outline">Details</Button>
      <Drawer.Backdrop>
        <Drawer.Content placement="right">
          <Drawer.Dialog className="sm:max-w-md">
            <Drawer.CloseTrigger />
            <Drawer.Header>
              <Drawer.Heading>Details</Drawer.Heading>
              <p className="text-sm text-muted">
                {PERIOD_LABEL[period]}, {range}
              </p>
            </Drawer.Header>
            <Drawer.Body className="flex flex-col gap-8">
              <section className="flex flex-col gap-3">
                <h3 className="text-sm font-medium">By model</h3>
                {c.models.length === 0 ? (
                  <p className="text-sm text-muted">No calls in this period.</p>
                ) : (
                  <dl className="flex flex-col gap-3">
                    {c.models.map((m) => (
                      <div
                        key={`${m.provider}-${m.kind}-${m.model}-${m.size}-${m.estimated}`}
                        className="flex items-baseline justify-between gap-4 text-sm"
                      >
                        <dt className="flex min-w-0 flex-col">
                          <span>
                            {modelName(m.model)}
                            {m.size && `, ${m.size}`}
                            <span className="text-muted">
                              {" "}
                              · {m.provider === "kie" ? "kie.ai" : "fal.ai"}
                              {m.estimated && ", estimated"}
                            </span>
                          </span>
                          <span className="text-xs text-muted tabular-nums">
                            {m.each_usd === null
                              ? `${plural(m.calls, "call")}, ${usdEach.format(m.usd / m.calls)} on average`
                              : `${count.format(m.calls)} × ${usdEach.format(m.each_usd)}`}
                          </span>
                        </dt>
                        <dd className="font-medium tabular-nums">{money(m.usd)}</dd>
                      </div>
                    ))}
                    <div className="flex items-baseline justify-between gap-4 border-t border-separator pt-3 text-sm">
                      <dt className="font-medium">Total</dt>
                      <dd className="font-semibold tabular-nums">{money(c.total_usd)}</dd>
                    </div>
                  </dl>
                )}
              </section>
              <section className="flex flex-col gap-3">
                <h3 className="text-sm font-medium">How it&apos;s counted</h3>
                <ul className="flex list-disc flex-col gap-2 pl-5 text-sm text-muted">
                  <li>
                    <span className="text-foreground">kie.ai: exact.</span> Each answer reports the credits it used,
                    and a credit costs $0.005.
                  </li>
                  <li>
                    <span className="text-foreground">fal.ai: list price.</span> SAM 3 reports no cost, so each
                    request counts as $0.005.
                  </li>
                  <li>
                    Failed calls cost nothing at either, so they aren&apos;t counted. Results the app reuses from
                    earlier calls are free too.
                  </li>
                  <li>
                    Spend until {since} is an estimate, made once from the AI results the app had kept (each one a
                    paid call): Gemini at about $0.001 each, Nano Banana by size ($0.045 at 4K, $0.03 at 2K), SAM 3 at
                    $0.005.
                  </li>
                  <li>Only this app&apos;s calls are counted, not other projects that share the same accounts.</li>
                </ul>
              </section>
            </Drawer.Body>
          </Drawer.Dialog>
        </Drawer.Content>
      </Drawer.Backdrop>
    </Drawer>
  );
}
