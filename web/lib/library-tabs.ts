// The library's tabs, and where a mockup stands in the one it was opened from. The tab and folder filter are kept in
// the mockup page's address (?tab=review&kind=murals), so it can step to the next mockup without going back.
import { usedFor, type Kind } from "./display";
import type { MockupSummary } from "./types";

export type KindFilter = "all" | Kind;

// The first four always show; the last two only while they hold something (or are open), so the others never move.
export const TABS: { id: string; label: string; always?: boolean; match: (m: MockupSummary) => boolean }[] = [
  {
    id: "review",
    label: "To review",
    always: true,
    match: (m) => (m.state === "ready" && !m.approved) || m.state === "needs_fix",
  },
  { id: "approved", label: "Approved", always: true, match: (m) => m.state === "ready" && m.approved },
  { id: "excluded", label: "Excluded", always: true, match: (m) => m.state === "excluded" },
  { id: "new", label: "Not prepared", always: true, match: (m) => m.state === "new" },
  { id: "preparing", label: "Preparing", match: (m) => m.state === "preparing" },
  { id: "failed", label: "Failed", match: (m) => m.state === "failed" },
];

type Params = Record<string, string | string[] | undefined>;

export function kindParam({ kind }: Params): KindFilter {
  return kind === "murals" || kind === "patterns" ? kind : "all";
}

export function listSearch(tab: string, kind: KindFilter): string {
  return `?tab=${tab}${kind === "all" ? "" : `&kind=${kind}`}`;
}

// The mockup's address within its list; without a list (a link from the bell) there's nothing to keep.
export function mockupHref(id: number, params: Params): string {
  const tab = TABS.find((t) => t.id === params.tab);
  return `/library/${id}${tab ? listSearch(tab.id, kindParam(params)) : ""}`;
}

export type Place = {
  tab: string;
  search: string; // the list's address, for the links to its mockups and back to the library
  label: string;
  position: number | null; // from 1; null once the mockup has left the list (approved, excluded, being prepared)
  total: number;
  prev: number | null;
  next: number | null;
};

// The neighbours go by the whole library's order, so a mockup that has left its list still has a next one, and they go
// round: from the last to the first. Opened without a list, a mockup is placed in its own tab.
export function placeOf(mockups: MockupSummary[], id: number, params: Params): Place {
  const at = mockups.findIndex((m) => m.id === id);
  const kind = kindParam(params);
  const own = TABS.find((t) => t.id !== "preparing" && at >= 0 && t.match(mockups[at]));
  const tab = TABS.find((t) => t.id === params.tab) ?? own ?? TABS[0];
  const listed = (m: MockupSummary) => tab.match(m) && (kind === "all" || usedFor(m.name, kind));
  const before = mockups.slice(0, Math.max(at, 0)).filter(listed);
  const after = mockups.slice(at + 1).filter(listed);
  const here = at >= 0 && listed(mockups[at]);
  return {
    tab: tab.id,
    search: listSearch(tab.id, kind),
    label: kind === "all" ? tab.label : `${tab.label}, ${kind}`,
    position: here ? before.length + 1 : null,
    total: before.length + after.length + (here ? 1 : 0),
    prev: (before.at(-1) ?? after.at(-1))?.id ?? null,
    next: (after[0] ?? before[0])?.id ?? null,
  };
}
