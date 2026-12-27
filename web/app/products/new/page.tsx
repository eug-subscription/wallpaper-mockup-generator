// New product (HANDOVER §7.2 screen 2): drop a design, pattern or mural, size, SKU and name.
import { Spinner } from "@heroui/react";
import { connection } from "next/server";
import { Suspense } from "react";
import { SetUpFirst } from "@/app/set-up-first";
import { api } from "@/lib/api";
import { InWorkspace } from "@/lib/in-workspace";
import type { AppSettings, Setup } from "@/lib/types";
import { NewProductForm } from "./new-product-form";

export default function NewProductPage() {
  return (
    <main className="mx-auto flex w-full max-w-7xl flex-col gap-8 px-6 pt-10 pb-16">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">New product</h1>
        <p className="text-sm text-muted">
          Upload a design: the app picks 10 rooms, places the design on each wall at true scale, and you review them.
        </p>
      </header>
      {/* the repeat starts at Settings › Defaults */}
      <Suspense fallback={<Spinner className="m-12" />}>
        <FormWithDefaults />
      </Suspense>
    </main>
  );
}

async function FormWithDefaults() {
  await connection();
  const [settings, setup] = await Promise.all([api<AppSettings>("/settings"), api<Setup>("/setup")]);
  // without an approved room there's nothing to pick from: a set of 10 would come back empty
  const ready = setup.library && setup.approved > 0;
  return (
    <InWorkspace>
      {ready ? (
        <NewProductForm defaultRepeat={settings.pattern_repeat_in} />
      ) : (
        <SetUpFirst setup={setup} page="new product" />
      )}
    </InWorkspace>
  );
}
