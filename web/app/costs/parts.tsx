"use client";
// What the Costs page and /admin's Costs share: the two services, how dollars are written, the period and the figures.
import { KPIGroup, Segment } from "@heroui-pro/react";
import { KPI } from "@heroui-pro/react/kpi";
import type { ReactNode } from "react";
import { Hover } from "@/lib/hover";
import { COST_PERIODS, type CostPeriod, type CostProvider } from "@/lib/types";

type Provider = { key: CostProvider; label: string; color: string; use: string };

export const PROVIDERS: Provider[] = [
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

// en-US so dollars read "$9.94" (en-GB writes "US$9.94"); dates stay British
const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const usdSmall = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumSignificantDigits: 2 });
export const count = new Intl.NumberFormat("en-GB");

// Small unit costs keep two significant digits ($0.0015), so they don't all round to $0.00.
export function money(v: number): string {
  return v !== 0 && Math.abs(v) < 0.01 ? usdSmall.format(v) : usd.format(v);
}

export function plural(n: number, word: string): string {
  return `${count.format(n)} ${word}${n === 1 ? "" : "s"}`;
}

export function Periods({ period, choose }: { period: CostPeriod; choose: (p: CostPeriod) => void }) {
  return (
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
  );
}

export function Separated({ children }: { children: ReactNode }) {
  return (
    <>
      <KPIGroup.Separator className="max-md:mx-4 max-md:my-0 max-md:h-px max-md:w-auto" />
      {children}
    </>
  );
}

export function Metric({ title, value, note }: { title: ReactNode; value: number; note: ReactNode }) {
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

export function ProviderMetric({ p, usd, note }: { p: Provider; usd: number; note: ReactNode }) {
  return (
    <Separated>
      <Metric
        title={
          <Hover label={`What ${p.label} is used for`} tip={p.use}>
            <span className="underline decoration-dotted underline-offset-2">{p.label}</span>
          </Hover>
        }
        value={usd}
        note={note}
      />
    </Separated>
  );
}
