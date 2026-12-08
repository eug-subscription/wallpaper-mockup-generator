// One mockup: previews, issues, facts and the admin's actions (HANDOVER §5.4, §7.2 screen 6).
import { Spinner } from "@heroui/react";
import { connection } from "next/server";
import { Suspense } from "react";
import { loadMockup } from "@/lib/load-mockup";
import { DetailView } from "./detail-view";

export default function MockupPage({ params }: PageProps<"/library/[id]">) {
  return (
    <Suspense fallback={<Spinner className="m-12" />}>
      <MockupData params={params} />
    </Suspense>
  );
}

async function MockupData({ params }: Pick<PageProps<"/library/[id]">, "params">) {
  await connection();
  const { id } = await params;
  return <DetailView m={await loadMockup(id)} />;
}
