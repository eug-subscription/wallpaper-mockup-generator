// /admin › Costs: every workspace's AI spending side by side, the total, and what's left on kie.ai.
import { Spinner } from "@heroui/react";
import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";
import { type AdminCosts, COST_PERIODS, type CostPeriod } from "@/lib/types";
import { adminApi, AdminShell } from "../shell";
import { AdminCostsView } from "./admin-costs-view";

export const metadata: Metadata = { title: "Costs of all workspaces · Mockup Generator" };

export default function AdminCostsPage({ searchParams }: PageProps<"/admin/costs">) {
  return (
    <Suspense fallback={<Spinner className="m-12" />}>
      <CostsData searchParams={searchParams} />
    </Suspense>
  );
}

async function CostsData({ searchParams }: Pick<PageProps<"/admin/costs">, "searchParams">) {
  await connection();
  // every period at once, so switching between them is instant
  const [{ period }, ...all] = await Promise.all([
    searchParams,
    ...COST_PERIODS.map(([p]) => adminApi<AdminCosts>(`/admin/costs?period=${p}`)),
  ]);
  const byPeriod = Object.fromEntries(all.map((c) => [c.period, c])) as Record<CostPeriod, AdminCosts>;
  const initial = COST_PERIODS.some(([p]) => p === period) ? (period as CostPeriod) : "month";
  return (
    <AdminShell tab="costs">
      <AdminCostsView byPeriod={byPeriod} initialPeriod={initial} />
    </AdminShell>
  );
}
