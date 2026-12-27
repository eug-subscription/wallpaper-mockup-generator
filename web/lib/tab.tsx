"use client";
// Which workspace this tab was opened in (WORKSPACES_PLAN.md): the first one it shows after a full load. A platform
// admin can open another in a second tab, and the server then answers this one with that workspace's data. So every
// page says whose data it shows (InTab), and a tab never turns into another workspace's page: it says to reload
// instead. Its actions carry the page's workspace (useTab), and the API refuses them once another one is open.
import { Button } from "@heroui/react";
import { createContext, type ReactNode, useContext, useLayoutEffect, useSyncExternalStore } from "react";

export const OTHER_WORKSPACE = "This tab shows another workspace: reload it";

// kept for as long as the page is loaded; only ever set in the browser
let own: string | null = null;
let stale = false;
const listeners = new Set<() => void>();
const subscribe = (f: () => void) => {
  listeners.add(f);
  return () => void listeners.delete(f);
};
const tell = () => listeners.forEach((f) => f());

function claim(tag: string) {
  if (own !== null) return;
  own = tag;
  tell();
}

// Another workspace is open now: the tab stops refreshing itself, and says so at the top (StaleTab).
export function markStale() {
  if (stale) return;
  stale = true;
  tell();
}

export function useStale(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => stale,
    () => false,
  );
}

// Whether what's shown for workspace `tag` belongs in this tab.
export function useOwn(tag: string | null): boolean {
  const mine = useSyncExternalStore(
    subscribe,
    () => own,
    () => null,
  );
  const fits = tag === null || mine === null || mine === tag;
  useLayoutEffect(() => {
    if (tag !== null) claim(tag);
    if (!fits) markStale();
  }, [tag, fits]);
  return fits;
}

const Tab = createContext("");

// The page's workspace, for its actions.
export function useTab(): string {
  return useContext(Tab);
}

export function InTab({ tag, children }: { tag: string; children: ReactNode }) {
  const fits = useOwn(tag);
  // StaleTab, in the top bar, says why there's nothing here
  return fits ? <Tab value={tag}>{children}</Tab> : null;
}

// Whether the tab's workspace is still the one open, asked before a page refreshes itself. With no answer it isn't
// refreshed this time; someone whose access has ended is, and lands on the sign-in page.
export async function stillOpen(tag: string): Promise<boolean> {
  const res = await fetch(`/api/open?w=${encodeURIComponent(tag)}`, { cache: "no-store" }).catch(() => null);
  if (res?.status === 409) markStale();
  return res !== null && (res.ok || res.status === 401 || res.status === 403);
}

// Loads the app from the start, once another workspace is open: a full load, as nothing of the one before may stay (what
// the router keeps of its pages, and what this file remembers).
export function startAfresh() {
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- router.push() would keep it
  window.location.assign("/");
}

export function StaleTab() {
  if (!useStale()) return null;
  return (
    // under the bar, wherever the page is scrolled to
    <div
      role="alert"
      className="sticky top-16 z-30 flex flex-wrap items-center justify-center gap-3 bg-warning-soft px-6 py-2 text-sm backdrop-blur-(--glass-blur)"
    >
      <span className="text-warning-soft-foreground">{OTHER_WORKSPACE}</span>
      <Button size="sm" variant="secondary" onPress={() => window.location.reload()}>
        Reload
      </Button>
    </div>
  );
}
