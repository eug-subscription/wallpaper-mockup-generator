// The fixer (HANDOVER §7.2 screen 7, RENDER_ENGINE §3.8): drag the wall's corners, brush wall in or out, set the
// ceiling height; saving re-prepares the mockup from cache.
import { Spinner } from "@heroui/react";
import { connection } from "next/server";
import { Suspense } from "react";
import { InWorkspace } from "@/lib/in-workspace";
import { mockupHref } from "@/lib/library-tabs";
import { loadMockup } from "@/lib/load-mockup";
import { Fixer } from "./fixer";

export default function FixPage({ params, searchParams }: PageProps<"/library/[id]/fix">) {
  return (
    <Suspense fallback={<Spinner className="m-12" />}>
      <FixData params={params} searchParams={searchParams} />
    </Suspense>
  );
}

async function FixData({ params, searchParams }: PageProps<"/library/[id]/fix">) {
  await connection();
  const { id } = await params;
  const m = await loadMockup(id);
  const prepared = m.files.includes("preview_plate.jpg") && m.files.includes("preview_mask.png");
  return (
    <InWorkspace>
      {prepared ? (
        <Fixer m={m} back={mockupHref(m.id, await searchParams)} />
      ) : (
        <p className="m-12 text-muted">This mockup has no template to fix yet. Prepare it first.</p>
      )}
    </InWorkspace>
  );
}
