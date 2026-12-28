"use client";
import { Button, Card, Chip, ToggleButton, ToggleButtonGroup } from "@heroui/react";
import { EmptyState } from "@heroui-pro/react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, useTransition } from "react";
import { when } from "@/lib/product-display";
import { settle } from "@/lib/settle";
import { startAfresh } from "@/lib/tab";
import type { AdminError, WorkspaceName } from "@/lib/types";
import { markErrorsSeen, openWorkspace } from "../actions";

export function ErrorsView({
  errors,
  workspaces,
  of,
}: {
  errors: AdminError[];
  workspaces: WorkspaceName[];
  of: string;
}) {
  const router = useRouter();
  // the server's own that are new: only the platform admin reads those, and seeing them here is reading them. The dots
  // stay while the page is open
  const [fresh] = useState(() => errors.filter((e) => !e.workspace && !e.seen).map((e) => e.id));
  const told = useRef(false);
  useEffect(() => {
    if (told.current || fresh.length === 0) return;
    told.current = true;
    void settle(markErrorsSeen(fresh));
  }, [fresh]);
  const filters = [{ tag: "", name: "All" }, ...workspaces, { tag: "server", name: "Server" }];
  return (
    <>
      <header className="flex flex-col gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight">Errors</h1>
          <p className="text-sm text-muted">
            Newest first, kept for 90 days. Each workspace sees its own under its bell, in plain words. The server’s own
            show only here.
          </p>
        </div>
        {/* scrolls sideways on a phone, or with many workspaces */}
        <div className="max-w-full overflow-x-auto">
          <ToggleButtonGroup
            className="w-max"
            aria-label="Whose errors"
            selectionMode="single"
            disallowEmptySelection
            selectedKeys={[of || "all"]}
            onSelectionChange={(keys) => {
              const key = String([...keys][0]);
              router.replace(key === "all" ? "/admin/errors" : `/admin/errors?of=${encodeURIComponent(key)}`);
            }}
          >
            {filters.map((f, i) => (
              <ToggleButton key={f.tag} id={f.tag || "all"} className="whitespace-nowrap">
                {i > 0 && <ToggleButtonGroup.Separator />}
                {f.name}
              </ToggleButton>
            ))}
          </ToggleButtonGroup>
        </div>
      </header>
      {errors.length === 0 ? (
        <Card>
          <EmptyState>
            <EmptyState.Header>
              <EmptyState.Title>No errors</EmptyState.Title>
            </EmptyState.Header>
          </EmptyState>
        </Card>
      ) : (
        <ul className="flex flex-col gap-3">
          {errors.map((e) => (
            <li key={`${e.workspace?.tag ?? "server"}-${e.id}`}>
              <ErrorCard e={e} isNew={fresh.includes(e.id)} />
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function ErrorCard({ e, isNew }: { e: AdminError; isNew: boolean }) {
  const [pending, start] = useTransition();
  const [failed, setFailed] = useState<string | null>(null);
  const { workspace, link } = e;
  // its page is that workspace's, which has to be the one open
  const open =
    workspace && link
      ? () =>
          start(async () => {
            const r = await settle(openWorkspace(workspace.tag));
            setFailed(r.ok ? null : r.error);
            if (r.ok) startAfresh(link);
          })
      : null;
  return (
    <Card>
      <Card.Header className="flex-row items-start justify-between gap-4">
        <div className="flex min-w-0 flex-col gap-1.5">
          <Card.Title className="flex items-baseline gap-2 wrap-anywhere">
            {isNew && <span role="img" aria-label="New" className="size-2 shrink-0 self-center rounded-full bg-danger" />}
            {e.title}
          </Card.Title>
          <div className="flex flex-wrap items-center gap-2 text-xs text-muted tabular-nums">
            <Chip size="sm" variant="soft" color={workspace ? "default" : "warning"}>
              {workspace?.name ?? "Server"}
            </Chip>
            <span>
              {when(e.last_at)}
              {e.count > 1 && ` · ${e.count} times since ${when(e.first_at)}`}
            </span>
          </div>
        </div>
        {open && (
          <Button size="sm" variant="secondary" isPending={pending} onPress={open}>
            Open
          </Button>
        )}
      </Card.Header>
      <Card.Content className="gap-2">
        {failed && <p className="text-sm text-danger">{failed}</p>}
        {e.message && <p className="text-sm wrap-anywhere text-muted">{e.message}</p>}
        {!workspace && link && <p className="text-xs wrap-anywhere text-muted">On {link}</p>}
        {e.detail && (
          <details className="text-xs">
            <summary className="cursor-(--cursor-interactive) text-muted hover:text-foreground">Details</summary>
            <pre className="mt-2 max-h-80 overflow-auto rounded-lg bg-surface-secondary p-3 text-[11px] leading-snug whitespace-pre-wrap">
              {e.detail}
            </pre>
          </details>
        )}
      </Card.Content>
    </Card>
  );
}
