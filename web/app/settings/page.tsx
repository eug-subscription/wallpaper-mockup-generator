// Settings (HANDOVER §7.2 screen 8): the Drive connection, the defaults, and the library-gaps report.
import { Card, Spinner } from "@heroui/react";
import { connection } from "next/server";
import { Suspense } from "react";
import { api } from "@/lib/api";
import type { DriveStatus } from "@/lib/types";
import { DriveCard } from "./drive-card";

type Gaps = Record<string, { counts: Record<string, number>; short: string[]; not_described: number }>;

export default function SettingsPage({ searchParams }: PageProps<"/settings">) {
  return (
    <main className="mx-auto flex w-full max-w-4xl flex-col gap-8 px-6 pt-10 pb-16">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>
        <p className="text-sm text-muted">Where finished products are saved, the defaults, and what the library lacks.</p>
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
  const [query, drive, settings, gaps] = await Promise.all([
    searchParams,
    api<DriveStatus>("/drive"),
    api<{ pattern_repeat_in: number; ceiling_ft: number }>("/settings"),
    api<Gaps>("/library/gaps"),
  ]);
  const err = typeof query.drive_error === "string" ? query.drive_error : null;
  return (
    <>
      <DriveCard
        drive={drive}
        pickerKey={process.env.GOOGLE_PICKER_API_KEY ?? ""}
        appId={process.env.GOOGLE_CLOUD_PROJECT_NUMBER ?? ""}
        canConnect={!!process.env.AUTH_URL && !!process.env.AUTH_GOOGLE_ID}
        justConnected={query.pick === "1"}
        error={err ? (DRIVE_ERRORS[err] ?? err) : null}
      />
      <Card>
        <Card.Header>
          <Card.Title>Defaults</Card.Title>
        </Card.Header>
        <Card.Content className="text-sm">
          <p>
            Pattern repeat {settings.pattern_repeat_in} in ({Math.round(settings.pattern_repeat_in * 2.54)} cm) unless
            set on the product · ceiling {settings.ceiling_ft} ft · Etsy 3000 × 2250, 2250 × 3000 or 2250 × 2250 (first
            photo always 4:3) · Shopify 2048 × 2048 · sRGB JPG.
          </p>
        </Card.Content>
      </Card>
      <Card>
        <Card.Header>
          <Card.Title>Library gaps</Card.Title>
          <Card.Description>What each folder&apos;s approved rooms can&apos;t fill well for a set of 10.</Card.Description>
        </Card.Header>
        <Card.Content className="flex flex-col gap-3 text-sm">
          {Object.entries(gaps).map(([folder, g]) => (
            <div key={folder}>
              <p className="font-medium">
                {folder}: {g.counts.rooms} rooms
              </p>
              <p className="text-muted">{g.short.length ? g.short.join(" · ") : "No gaps."}</p>
            </div>
          ))}
        </Card.Content>
      </Card>
    </>
  );
}
