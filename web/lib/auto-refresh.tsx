"use client";
// Re-fetches the page's server data every few seconds while something is preparing. First it asks whether the tab's
// workspace is still the one open: once it isn't, the page stops refreshing and says so (lib/tab.tsx).
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { stillOpen, useStale, useTab } from "./tab";

export function AutoRefresh({ active, seconds = 5 }: { active: boolean; seconds?: number }) {
  const router = useRouter();
  const tab = useTab();
  const stale = useStale();
  useEffect(() => {
    if (!active || stale) return;
    let asking = false;
    let gone = false;
    const t = setInterval(async () => {
      if (asking) return;
      asking = true;
      const open = await stillOpen(tab);
      asking = false;
      if (open && !gone) router.refresh();
    }, seconds * 1000);
    return () => {
      gone = true;
      clearInterval(t);
    };
  }, [active, seconds, router, tab, stale]);
  return null;
}
