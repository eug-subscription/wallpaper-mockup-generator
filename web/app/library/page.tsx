// Admin library (HANDOVER §7.2 screen 6): every mockup with its state, issues and checkerboard preview, and the
// Gaps tab: what the approved rooms can't supply for a set of 10.
import { Spinner } from "@heroui/react";
import { connection } from "next/server";
import { Suspense } from "react";
import { SetUpFirst } from "@/app/set-up-first";
import { api } from "@/lib/api";
import { InWorkspace } from "@/lib/in-workspace";
import { kindParam } from "@/lib/library-tabs";
import type { Library, LibraryGaps, Setup } from "@/lib/types";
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
  const [params, library, settings, gaps, setup] = await Promise.all([
    searchParams,
    api<Library>("/mockups"),
    api<{ auto_prepare: boolean }>("/settings"),
    api<LibraryGaps>("/library/gaps"),
    api<Setup>("/setup"),
  ]);
  return (
    <InWorkspace>
      {setup.library ? (
        <LibraryView
          library={library}
          gaps={gaps}
          autoPrepare={settings.auto_prepare}
          initialTab={typeof params.tab === "string" ? params.tab : "review"}
          initialKind={kindParam(params)}
        />
      ) : (
        <main className="mx-auto flex w-full max-w-7xl flex-col gap-8 px-6 pt-10 pb-16">
          <h1 className="text-2xl font-semibold tracking-tight">Mockup library</h1>
          <SetUpFirst setup={setup} page="library" />
        </main>
      )}
    </InWorkspace>
  );
}
