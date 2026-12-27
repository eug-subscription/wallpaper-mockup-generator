// Around what every page shows of a workspace: says which one it is, so that a tab left open on another never turns into
// it (lib/tab.tsx), and so that its actions name it.
import { redirect } from "next/navigation";
import type { ReactNode } from "react";
import { api, whoami } from "./api";
import { InTab } from "./tab";
import type { Me } from "./types";

export async function InWorkspace({ children }: { children: ReactNode }) {
  // refused: asked again by itself, for the way out
  const me = (await whoami()) ?? (await api<Me>("/me"));
  if (!me.workspace) redirect("/admin");
  return <InTab tag={me.workspace.tag}>{children}</InTab>;
}
