"use client";
// The bell in the top bar (owner, 10 Dec 2026: "just show errors inside of the app"): what went wrong (api/alerts.py),
// with a count of the unread. Opening it lists them, newest first, and marks the ones it shows read.
import { Bell } from "@gravity-ui/icons";
import { Badge, Button, Drawer, Spinner, Tooltip } from "@heroui/react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { markStale, useStale } from "@/lib/tab";
import type { AlertItem, AlertList, Failed } from "@/lib/types";

const POLL_MS = 60_000;
const TIME = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit" });
const DAY_TIME = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

// `asked`: by opening the panel, not the count's own look every minute. Only then is someone whose access has ended taken
// to the sign-in page, as with any other press.
async function load(tab: string, limit: number, asked = false): Promise<AlertList | null> {
  try {
    const res = await fetch(`/api/alerts?limit=${limit}&w=${encodeURIComponent(tab)}`, { cache: "no-store" });
    if (res.status === 409) markStale(); // another workspace is open now: its errors aren't this tab's
    if (res.ok) return (await res.json()) as AlertList;
    const { to } = (await res.json()) as Partial<Failed>;
    if (asked && to) window.location.assign(to);
    return null;
  } catch {
    return null;
  }
}

function when(iso: string): string {
  const d = new Date(iso);
  return d.toDateString() === new Date().toDateString() ? `Today, ${TIME.format(d)}` : DAY_TIME.format(d);
}

// `tab`: the workspace this tab was opened in.
export function AlertsBell({ tab }: { tab: string }) {
  const stale = useStale();
  const [unread, setUnread] = useState(0);
  // "failed": the list couldn't be loaded (it used to say "No errors.")
  const [items, setItems] = useState<AlertItem[] | "failed" | null>(null);
  const [open, setOpen] = useState(false);

  // the count: now, every minute while the tab is shown, and when it's shown again
  useEffect(() => {
    if (stale) return;
    let alive = true;
    const tick = async () => {
      if (document.visibilityState !== "visible") return;
      const list = await load(tab, 0);
      if (alive && list) setUnread(list.unread);
    };
    void tick();
    const timer = setInterval(tick, POLL_MS);
    document.addEventListener("visibilitychange", tick);
    return () => {
      alive = false;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", tick);
    };
  }, [tab, stale]);

  const openChange = async (next: boolean) => {
    setOpen(next);
    if (!next) return;
    setItems(null);
    const list = await load(tab, Math.min(200, Math.max(50, unread)), true); // every unread one, up to 200
    if (!list) return setItems("failed");
    setItems(list.alerts); // the unread keep their dot while the panel is open
    const shown = list.alerts.filter((a) => !a.seen).map((a) => a.id);
    if (shown.length > 0) {
      const res = await fetch(`/api/alerts?w=${encodeURIComponent(tab)}`, {
        method: "POST",
        body: JSON.stringify({ ids: shown }),
      }).catch(() => null);
      // a platform admin's look leaves the workspace's own unread for its members
      const { seen = 0 } = res?.ok ? ((await res.json()) as { seen?: number }) : {};
      setUnread(Math.max(0, list.unread - seen));
    }
  };

  return (
    <Drawer isOpen={open} onOpenChange={openChange}>
      <Tooltip>
        <Badge.Anchor>
          <Button isIconOnly size="sm" variant="ghost" aria-label={unread ? `Errors, ${unread} new` : "Errors"}>
            <Bell />
          </Button>
          {unread > 0 && (
            <Badge color="danger" size="sm" className="tabular-nums">
              {unread > 99 ? "99+" : unread}
            </Badge>
          )}
        </Badge.Anchor>
        <Tooltip.Content>Errors</Tooltip.Content>
      </Tooltip>
      <Drawer.Backdrop>
        <Drawer.Content placement="right">
          <Drawer.Dialog className="sm:max-w-md">
            <Drawer.CloseTrigger />
            <Drawer.Header>
              <Drawer.Heading>Errors</Drawer.Heading>
              <p className="text-sm text-muted">What went wrong in the app, newest first, kept for 90 days.</p>
            </Drawer.Header>
            <Drawer.Body>
              {items === null ? (
                <Spinner className="mx-auto my-8" />
              ) : items === "failed" ? (
                <p className="text-sm text-danger">Couldn’t load the errors. Close this and open it again.</p>
              ) : items.length === 0 ? (
                <p className="text-sm text-muted">No errors.</p>
              ) : (
                <ul className="flex flex-col gap-6">
                  {items.map((a) => (
                    <Row key={a.id} alert={a} onFollow={() => setOpen(false)} />
                  ))}
                </ul>
              )}
            </Drawer.Body>
          </Drawer.Dialog>
        </Drawer.Content>
      </Drawer.Backdrop>
    </Drawer>
  );
}

function Row({ alert: a, onFollow }: { alert: AlertItem; onFollow: () => void }) {
  return (
    <li className="flex items-start gap-2">
      {/* the dot's place is kept on read rows too, so every row lines up */}
      <span
        className={`mt-1.5 size-2 shrink-0 rounded-full ${a.seen ? "" : "bg-danger"}`}
        aria-label={a.seen ? undefined : "New"}
      />
      <div className="flex min-w-0 flex-1 flex-col gap-2">
        <div className="flex items-start gap-3">
          <div className="flex min-w-0 flex-1 flex-col gap-0.5">
            <p className="text-sm font-medium">{a.title}</p>
            <p className="text-xs text-muted tabular-nums">
              {when(a.last_at)}
              {a.count > 1 && ` · ${a.count} times since ${when(a.first_at)}`}
            </p>
          </div>
          {a.link && (
            <Link href={a.link} onClick={onFollow} className="shrink-0 text-xs font-medium hover:underline">
              Open
            </Link>
          )}
        </div>
        {a.message && <p className="text-xs break-words text-muted">{a.message}</p>}
        {a.detail && (
          <details className="text-xs">
            <summary className="cursor-(--cursor-interactive) text-muted hover:text-foreground">Details</summary>
            <pre className="mt-2 max-h-60 overflow-auto rounded-lg bg-surface p-2 text-[11px] leading-snug whitespace-pre-wrap">
              {a.detail}
            </pre>
          </details>
        )}
      </div>
    </li>
  );
}
