// Around each of the platform admin's pages (WORKSPACES_PLAN.md, "Admin page"): its tabs, and nothing at all for anyone
// else, for whom these pages aren't there.
import { notFound } from "next/navigation";
import type { ReactNode } from "react";
import { api, ApiError } from "@/lib/api";
import type { Me } from "@/lib/types";
import { type AdminTab, AdminTabs } from "./tabs";

export async function AdminShell({ tab, children }: { tab: AdminTab; children: ReactNode }) {
  const me = await api<Me>("/me");
  if (!me.admin) notFound();
  return (
    <main className="mx-auto flex w-full max-w-4xl flex-col gap-8 px-6 pt-8 pb-16">
      <AdminTabs tab={tab} errors={me.errors ?? 0} />
      {children}
    </main>
  );
}

// An answer of /admin's own; for anyone else the API says there's no such page.
export async function adminApi<T>(path: string): Promise<T> {
  try {
    return await api<T>(path);
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) notFound();
    throw e;
  }
}
