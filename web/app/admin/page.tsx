// The platform admin's page (WORKSPACES_PLAN.md, "Admin page"): every workspace with its members and how far its setting
// up has got. For anyone else it isn't there. Costs, errors, pausing and the spending cap come with step 3.
import { Spinner } from "@heroui/react";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";
import { api, ApiError } from "@/lib/api";
import type { AdminWorkspace, Me } from "@/lib/types";
import { AdminView } from "./admin-view";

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
    api<{ workspaces: AdminWorkspace[] }>("/admin/workspaces").catch((e) => {
      if (e instanceof ApiError && e.status === 404) notFound();
      throw e;
    }),
  ]);
  return <AdminView workspaces={workspaces} open={me.workspace?.tag ?? null} />;
}
