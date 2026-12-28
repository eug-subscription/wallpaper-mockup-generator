"use client";
import { Chip, Tabs } from "@heroui/react";
import { useRouter } from "next/navigation";

const TABS = [
  { id: "workspaces", label: "Workspaces", href: "/admin" },
  { id: "costs", label: "Costs", href: "/admin/costs" },
  { id: "errors", label: "Errors", href: "/admin/errors" },
  { id: "server", label: "Server", href: "/admin/server" },
] as const;

export type AdminTab = (typeof TABS)[number]["id"];

// `errors`: how many no workspace caused are unread.
export function AdminTabs({ tab, errors }: { tab: AdminTab; errors: number }) {
  const router = useRouter();
  const open = (id: string) => router.push(TABS.find((t) => t.id === id)?.href ?? "/admin");
  return (
    <Tabs selectedKey={tab} onSelectionChange={(k) => open(String(k))} className="min-w-0 max-w-full">
      <Tabs.ListContainer className="w-fit max-w-full overflow-x-auto">
        <Tabs.List aria-label="Admin">
          {TABS.map((t) => (
            <Tabs.Tab key={t.id} id={t.id} className="gap-2 whitespace-nowrap">
              {t.label}
              {t.id === "errors" && errors > 0 && (
                <Chip size="sm" variant="soft" color="danger" className="tabular-nums">
                  {errors}
                </Chip>
              )}
              <Tabs.Indicator />
            </Tabs.Tab>
          ))}
        </Tabs.List>
      </Tabs.ListContainer>
    </Tabs>
  );
}
