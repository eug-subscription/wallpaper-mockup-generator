// Admin library (HANDOVER §7.2 screen 6): every mockup with its state, issues and checkerboard preview, and the
// Gaps tab: what the approved rooms can't supply for a set of 10.
import { Spinner } from "@heroui/react";
import { connection } from "next/server";
import { Suspense } from "react";
import { api } from "@/lib/api";
import { kindParam } from "@/lib/library-tabs";
import type { Library, LibraryGaps } from "@/lib/types";
import { LibraryView } from "./library-view";

export default function LibraryPage({ searchParams }: PageProps<"/library">) {
  return (
    <Suspense fallback={<Spinner className="m-12" />}>
      <LibraryData searchParams={searchParams} />
    </Suspense>
  );
}

async function LibraryData({ searchParams }: Pick<PageProps<"/library">, "searchParams">) {
  await connection();
  const [params, library, settings, gaps] = await Promise.all([
    searchParams,
    api<Library>("/mockups"),
    api<{ auto_prepare: boolean }>("/settings"),
    api<LibraryGaps>("/library/gaps"),
  ]);
  return (
    <LibraryView
      library={library}
      gaps={gaps}
      autoPrepare={settings.auto_prepare}
      initialTab={typeof params.tab === "string" ? params.tab : "review"}
      initialKind={kindParam(params)}
    />
  );
}
