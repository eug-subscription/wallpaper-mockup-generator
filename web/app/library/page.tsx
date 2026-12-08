// Admin library (HANDOVER §7.2 screen 6): every mockup with its state, issues and checkerboard preview.
import { Spinner } from "@heroui/react";
import { connection } from "next/server";
import { Suspense } from "react";
import { api } from "@/lib/api";
import type { Library } from "@/lib/types";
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
  const [{ tab }, library, settings] = await Promise.all([
    searchParams,
    api<Library>("/mockups"),
    api<{ auto_prepare: boolean }>("/settings"),
  ]);
  return (
    <LibraryView
      library={library}
      autoPrepare={settings.auto_prepare}
      initialTab={typeof tab === "string" ? tab : "review"}
    />
  );
}
