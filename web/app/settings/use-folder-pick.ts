"use client";
// Picking a folder in Google Picker with the workspace's own Drive connection: for the output folder and the library's.
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { pickFolder, type PickerKeys } from "@/lib/picker";
import { settle } from "@/lib/settle";
import { useTab } from "@/lib/tab";
import type { ActionResult } from "@/lib/types";
import { pickerToken } from "./actions";

export function useFolderPick(keys: PickerKeys, title: string, keep: (tab: string, id: string) => Promise<ActionResult>) {
  const router = useRouter();
  const tab = useTab();
  const [picking, start] = useTransition();
  const [error, setError] = useState<string | null>(null);

  const pick = () =>
    start(async () => {
      setError(null);
      if (!keys.pickerKey || !keys.appId) return setError("Picking a folder isn’t set up on the server yet.");
      const t = await settle(pickerToken(tab));
      if (!t.ok) return setError(t.error);
      try {
        await pickFolder(keys, t.token, title, (id) =>
          start(async () => {
            const r = await settle(keep(tab, id));
            setError(r.ok ? null : r.error);
            if (r.ok) router.replace("/settings", { scroll: false });
          }),
        );
      } catch (e) {
        setError(e instanceof Error ? e.message : "Google Picker failed.");
      }
    });
  return { pick, picking, error, setError };
}
