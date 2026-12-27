// One mockup: previews, issues, facts, the admin's actions, and the steps to the mockups beside it in the library's
// list (HANDOVER §5.4, §7.2 screen 6).
import { Spinner } from "@heroui/react";
import { connection } from "next/server";
import { Suspense } from "react";
import { api } from "@/lib/api";
import { InWorkspace } from "@/lib/in-workspace";
import { placeOf } from "@/lib/library-tabs";
import { loadMockup } from "@/lib/load-mockup";
import type { Library } from "@/lib/types";
import { DetailView } from "./detail-view";

export default function MockupPage({ params, searchParams }: PageProps<"/library/[id]">) {
  return (
    <Suspense fallback={<Spinner className="m-12" />}>
      <MockupData params={params} searchParams={searchParams} />
    </Suspense>
  );
}

async function MockupData({ params, searchParams }: PageProps<"/library/[id]">) {
  await connection();
  const [{ id }, list] = await Promise.all([params, searchParams]);
  const [m, { mockups }] = await Promise.all([loadMockup(id), api<Library>("/mockups")]);
  return (
    <InWorkspace>
      <DetailView m={m} place={placeOf(mockups, m.id, list)} />
    </InWorkspace>
  );
}
