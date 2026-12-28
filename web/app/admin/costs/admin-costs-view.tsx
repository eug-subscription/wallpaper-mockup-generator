"use client";
import { DataGrid, type DataGridColumn, KPIGroup } from "@heroui-pro/react";
import { KPI } from "@heroui-pro/react/kpi";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Metric, money, Periods, plural, PROVIDERS, ProviderMetric, Separated, count } from "@/app/costs/parts";
import type { AdminCosts, CostPeriod } from "@/lib/types";

type Row = AdminCosts["workspaces"][number];

const number = "whitespace-nowrap tabular-nums";
const COLUMNS: DataGridColumn<Row>[] = [
  {
    id: "name",
    header: "Workspace",
    isRowHeader: true,
    allowsSorting: true,
    sortFn: (a, b) => a.name.localeCompare(b.name, "en", { sensitivity: "base" }),
    cell: (w) => <span className="font-medium">{w.name}</span>,
  },
  // beside the name, so a phone shows it without scrolling the table
  {
    id: "total",
    header: "Total",
    align: "end",
    allowsSorting: true,
    sortFn: (a, b) => a.total_usd - b.total_usd,
    cellClassName: `${number} font-medium`,
    cell: (w) => money(w.total_usd),
  },
  {
    id: "prepare",
    header: "Preparing rooms",
    align: "end",
    cellClassName: number,
    cell: (w) => money(w.purposes.prepare),
  },
  { id: "product", header: "Products", align: "end", cellClassName: number, cell: (w) => money(w.purposes.product) },
  {
    id: "other",
    header: "Other",
    align: "end",
    cellClassName: number,
    // calls for tests, and the estimate of what was spent before calls were recorded
    cell: (w) => money(w.purposes.other + w.purposes.estimate),
  },
];

type Props = { byPeriod: Record<CostPeriod, AdminCosts>; initialPeriod: CostPeriod };

export function AdminCostsView({ byPeriod, initialPeriod }: Props) {
  const router = useRouter();
  const [period, setPeriod] = useState(initialPeriod);
  const c = byPeriod[period];
  const choose = (p: CostPeriod) => {
    setPeriod(p);
    router.replace(`/admin/costs?period=${p}`, { scroll: false });
  };
  return (
    <>
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight">Costs</h1>
          <p className="text-sm text-muted">What every workspace spent on AI, on the shared kie.ai and fal.ai accounts.</p>
        </div>
        <Periods period={period} choose={choose} />
      </header>
      <KPIGroup className="max-md:flex-col">
        <Metric title="Total" value={c.total.total_usd} note={plural(c.total.calls, "call")} />
        {PROVIDERS.map((p) => (
          <ProviderMetric key={p.key} p={p} usd={c.total.providers[p.key]} note="all workspaces" />
        ))}
        <Separated>
          {c.balance ? (
            <Metric
              title="kie.ai balance"
              value={c.balance.usd}
              note={`${count.format(Math.round(c.balance.credits))} credits left`}
            />
          ) : (
            <KPI>
              <KPI.Header>
                <KPI.Title>kie.ai balance</KPI.Title>
              </KPI.Header>
              <KPI.Content>
                <span className="text-sm text-muted">Couldn’t be read just now.</span>
              </KPI.Content>
            </KPI>
          )}
        </Separated>
      </KPIGroup>
      <DataGrid
        aria-label="Spending by workspace"
        columns={COLUMNS}
        data={c.workspaces}
        getRowId={(w) => w.tag}
        defaultSortDescriptor={{ column: "total", direction: "descending" }}
      />
    </>
  );
}
