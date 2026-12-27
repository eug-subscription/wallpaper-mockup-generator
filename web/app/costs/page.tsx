// Costs (HANDOVER §7.2 screen 9): what this app spent on kie.ai and fal.ai, recorded call by call (api/costs.py).
import { Spinner } from "@heroui/react";
import { connection } from "next/server";
import { Suspense } from "react";
import { api } from "@/lib/api";
import { InWorkspace } from "@/lib/in-workspace";
import { COST_PERIODS, type CostPeriod, type Costs } from "@/lib/types";
import { CostsView } from "./costs-view";

export default function CostsPage({ searchParams }: PageProps<"/costs">) {
  return (
    <Suspense fallback={<Spinner className="m-12" />}>
      <CostsData searchParams={searchParams} />
    </Suspense>
  );
}

async function CostsData({ searchParams }: Pick<PageProps<"/costs">, "searchParams">) {
  await connection();
  // every period at once, so switching between them is instant
  const [{ period }, ...all] = await Promise.all([
    searchParams,
    ...COST_PERIODS.map(([p]) => api<Costs>(`/costs?period=${p}`)),
  ]);
  const byPeriod = Object.fromEntries(all.map((c) => [c.period, c])) as Record<CostPeriod, Costs>;
  const initial = COST_PERIODS.some(([p]) => p === period) ? (period as CostPeriod) : "month";
  return (
    <InWorkspace>
      <CostsView byPeriod={byPeriod} initialPeriod={initial} />
    </InWorkspace>
  );
}
