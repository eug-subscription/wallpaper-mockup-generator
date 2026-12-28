// The platform admin's first page (WORKSPACES_PLAN.md, "Admin page"): every workspace with its members, how far its
// setting up has got, and what it spends. For anyone else it isn't there.
import { Spinner } from "@heroui/react";
import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";
import { api } from "@/lib/api";
import type { AdminWorkspace, Me } from "@/lib/types";
import { AdminView } from "./admin-view";
import { adminApi, AdminShell } from "./shell";

export const metadata: Metadata = { title: "Workspaces · Mockup Generator" };

export default function AdminPage() {
  return (
    <Suspense fallback={<Spinner className="m-12" />}>
      <AdminData />
    </Suspense>
  );
}

async function AdminData() {
  await connection();
  const [me, { workspaces }] = await Promise.all([
    api<Me>("/me"),
    adminApi<{ workspaces: AdminWorkspace[] }>("/admin/workspaces"),
  ]);
  return (
    <AdminShell tab="workspaces">
      <AdminView workspaces={workspaces} open={me.workspace?.tag ?? null} />
    </AdminShell>
  );
}
