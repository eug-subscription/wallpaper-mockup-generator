// /admin › Errors: every workspace's in full, each labelled with its workspace, and the server's own, which no workspace
// caused: low disk space, a scheduled job failing for everyone, the web app's own.
import { Spinner } from "@heroui/react";
import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";
import { api } from "@/lib/api";
import type { AdminErrors, Me } from "@/lib/types";
import { adminApi, AdminShell } from "../shell";
import { ErrorsView } from "./errors-view";

export const metadata: Metadata = { title: "Errors of all workspaces · Mockup Generator" };

export default function AdminErrorsPage({ searchParams }: PageProps<"/admin/errors">) {
  return (
    <Suspense fallback={<Spinner className="m-12" />}>
      <ErrorsData searchParams={searchParams} />
    </Suspense>
  );
}

async function ErrorsData({ searchParams }: Pick<PageProps<"/admin/errors">, "searchParams">) {
  await connection();
  const [params, me] = await Promise.all([searchParams, api<Me>("/me")]);
  const asked = typeof params.of === "string" ? params.of : "";
  const known = asked === "server" || me.workspaces?.some((w) => w.tag === asked);
  const of = known ? asked : "";
  const { errors } = await adminApi<AdminErrors>(`/admin/errors?of=${encodeURIComponent(of)}`);
  return (
    <AdminShell tab="errors">
      {/* a new list for each filter, so the dots are those of what it shows */}
      <ErrorsView key={of} errors={errors} workspaces={me.workspaces ?? []} of={of} />
    </AdminShell>
  );
}
