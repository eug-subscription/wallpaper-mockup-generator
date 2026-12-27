// Settings (HANDOVER §7.2 screen 8): the workspace's connections, its library folder, its shops and what its Shopify
// drafts say, the designs its rooms are shown with, the defaults, and how the app is set up. In the order a new
// workspace sets them (WORKSPACES_PLAN.md). The library-gaps report is on the Library's Gaps tab (owner, 10 Dec 2026).
import { Spinner } from "@heroui/react";
import { connection } from "next/server";
import { Suspense } from "react";
import { api } from "@/lib/api";
import { InWorkspace } from "@/lib/in-workspace";
import type {
  About,
  AppSettings,
  DriveStatus,
  LibraryFolder,
  ReviewDesigns,
  ShopifyClaimsView,
  ShopifyStatus,
} from "@/lib/types";
import { ClaimsSection } from "./claims-section";
import { DriveSection } from "./drive-section";
import { LibrarySection } from "./library-section";
import { ReviewDesignsSection } from "./review-designs-section";
import { SettingsView } from "./settings-view";
import { ShopifySection } from "./shopify-section";
import { ShopsSection } from "./shops-section";

export default function SettingsPage({ searchParams }: PageProps<"/settings">) {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-8 px-6 pt-10 pb-16">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>
        <p className="text-sm text-muted">Where your room photos come from, where finished products go, and the defaults.</p>
      </header>
      <Suspense fallback={<Spinner className="m-12" />}>
        <SettingsData searchParams={searchParams} />
      </Suspense>
    </main>
  );
}

const DRIVE_ERRORS: Record<string, string> = {
  not_configured: "Google isn’t set up on the server yet.",
  api: "The app didn’t answer. Try Connect Drive again.",
  other_workspace: "Drive wasn’t connected: another workspace was opened in this browser meanwhile. Try again from here.",
  state: "The Google sign-in didn't match this browser's request. Try Connect Drive again.",
  access_denied: "Google access was declined.",
};

async function SettingsData({ searchParams }: Pick<PageProps<"/settings">, "searchParams">) {
  await connection();
  const [query, drive, library, shopify, claims, designs, settings, about] = await Promise.all([
    searchParams,
    api<DriveStatus>("/drive"),
    api<LibraryFolder>("/library/folder"),
    api<ShopifyStatus>("/shopify"),
    api<ShopifyClaimsView>("/shopify/claims"),
    api<ReviewDesigns>("/review-designs"),
    api<AppSettings>("/settings"),
    api<About>("/about"),
  ]);
  const err = typeof query.drive_error === "string" ? query.drive_error : null;
  const keys = {
    pickerKey: process.env.GOOGLE_PICKER_API_KEY ?? "",
    appId: process.env.GOOGLE_CLOUD_PROJECT_NUMBER ?? "",
  };
  return (
    <InWorkspace>
      <DriveSection
        drive={drive}
        keys={keys}
        canConnect={!!process.env.AUTH_URL && !!process.env.AUTH_GOOGLE_ID}
        justConnected={query.pick === "1"}
        error={err ? (DRIVE_ERRORS[err] ?? err) : null}
      />
      <LibrarySection library={library} connected={drive.connected} keys={keys} />
      <ShopsSection settings={settings} />
      <ShopifySection shopify={shopify} />
      {(shopify.connected || claims.set) && <ClaimsSection claims={claims} />}
      <ReviewDesignsSection designs={designs} />
      <SettingsView settings={settings} about={about} />
    </InWorkspace>
  );
}
