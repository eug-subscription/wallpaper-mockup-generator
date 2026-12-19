// Settings (HANDOVER §7.2 screen 8): the Drive and Shopify connections, the defaults, and how the app is set up. The library-gaps
// report moved to the Library's Gaps tab (owner, 10 Dec 2026).
import { Spinner } from "@heroui/react";
import { connection } from "next/server";
import { Suspense } from "react";
import { api } from "@/lib/api";
import type { About, AppSettings, DriveStatus, ShopifyStatus } from "@/lib/types";
import { DriveSection } from "./drive-section";
import { SettingsView } from "./settings-view";
import { ShopifySection } from "./shopify-section";

export default function SettingsPage({ searchParams }: PageProps<"/settings">) {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-8 px-6 pt-10 pb-16">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>
        <p className="text-sm text-muted">Where finished products are saved, the defaults, and how the app is set up.</p>
      </header>
      <Suspense fallback={<Spinner className="m-12" />}>
        <SettingsData searchParams={searchParams} />
      </Suspense>
    </main>
  );
}

const DRIVE_ERRORS: Record<string, string> = {
  not_configured: "Google isn't set up yet: AUTH_URL and AUTH_GOOGLE_ID are missing (HANDOVER §11, step 12).",
  state: "The Google sign-in didn't match this browser's request. Try Connect Drive again.",
  access_denied: "Google access was declined.",
};

async function SettingsData({ searchParams }: Pick<PageProps<"/settings">, "searchParams">) {
  await connection();
  const [query, drive, shopify, settings, about] = await Promise.all([
    searchParams,
    api<DriveStatus>("/drive"),
    api<ShopifyStatus>("/shopify"),
    api<AppSettings>("/settings"),
    api<About>("/about"),
  ]);
  const err = typeof query.drive_error === "string" ? query.drive_error : null;
  return (
    <>
      <DriveSection
        drive={drive}
        pickerKey={process.env.GOOGLE_PICKER_API_KEY ?? ""}
        appId={process.env.GOOGLE_CLOUD_PROJECT_NUMBER ?? ""}
        canConnect={!!process.env.AUTH_URL && !!process.env.AUTH_GOOGLE_ID}
        justConnected={query.pick === "1"}
        error={err ? (DRIVE_ERRORS[err] ?? err) : null}
      />
      <ShopifySection shopify={shopify} />
      <SettingsView settings={settings} about={about} />
    </>
  );
}
