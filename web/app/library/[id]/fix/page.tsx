// The fixer (HANDOVER §7.2 screen 7, RENDER_ENGINE §3.8): drag the wall's corners, brush wall in or out, set the
// ceiling height; saving re-prepares the mockup from cache.
import { Spinner } from "@heroui/react";
import { connection } from "next/server";
import { Suspense } from "react";
import { loadMockup } from "@/lib/load-mockup";
import { Fixer } from "./fixer";

export default function FixPage({ params }: PageProps<"/library/[id]/fix">) {
  return (
    <Suspense fallback={<Spinner className="m-12" />}>
      <FixData params={params} />
    </Suspense>
  );
}

async function FixData({ params }: Pick<PageProps<"/library/[id]/fix">, "params">) {
  await connection();
  const { id } = await params;
  const m = await loadMockup(id);
  if (!m.files.includes("preview_plate.jpg") || !m.files.includes("preview_mask.png")) {
    return <p className="m-12 text-muted">This mockup has no template to fix yet. Prepare it first.</p>;
  }
  return <Fixer m={m} />;
}
