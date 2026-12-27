"use client";
// Library and New product in a workspace that isn't set up for them yet: what's done, what's next and where
// (WORKSPACES_PLAN.md, "Setting up a new workspace").
import { Check } from "@gravity-ui/icons";
import { Card } from "@heroui/react";
import { buttonVariants } from "@heroui/styles";
import Link from "next/link";
import type { Setup } from "@/lib/types";

export function SetUpFirst({ setup: s, page }: { setup: Setup; page: "library" | "new product" }) {
  const steps = [
    {
      title: "Connect Google Drive",
      detail: "With the Google account whose Drive your room photos are in.",
      done: s.drive,
      href: "/settings",
      button: "Open Settings",
    },
    {
      title: "Pick the library folder",
      detail: "Share it with the app’s address, then press Check.",
      done: s.library,
      href: "/settings",
      button: "Open Settings",
    },
    ...(page === "new product"
      ? [
          {
            title: "Prepare your photos and approve the rooms",
            detail: "A product’s 10 rooms are picked from the ones you’ve approved.",
            done: s.approved > 0,
            href: s.photos ? "/library?tab=new" : "/library",
            button: "Open Library",
          },
        ]
      : []),
  ];
  const next = steps.findIndex((x) => !x.done);
  return (
    <Card className="w-full max-w-2xl">
      <Card.Header>
        <Card.Title>{page === "library" ? "Set up your library first" : "Before your first product"}</Card.Title>
        <Card.Description>
          {page === "library"
            ? "The photos in your folder show here, to prepare and approve."
            : "The app needs rooms to hang your designs in."}
        </Card.Description>
      </Card.Header>
      <Card.Content>
        <ol className="flex flex-col divide-y divide-separator">
          {steps.map((x, i) => (
            <li key={x.title} className="flex items-center gap-4 py-4 first:pt-0 last:pb-0">
              <span
                aria-label={x.done ? "Done" : undefined}
                className={`flex size-7 shrink-0 items-center justify-center rounded-full text-xs font-medium tabular-nums ${
                  x.done ? "bg-success-soft text-success-soft-foreground" : "bg-surface-secondary"
                }`}
              >
                {x.done ? <Check className="size-4" /> : i + 1}
              </span>
              <div className={`flex min-w-0 flex-1 flex-col gap-0.5 ${x.done ? "text-muted" : ""}`}>
                <p className="text-sm font-medium">{x.title}</p>
                {!x.done && <p className="text-sm text-muted">{x.detail}</p>}
              </div>
              {i === next && (
                <Link href={x.href} className={buttonVariants({ size: "sm" })}>
                  {x.button}
                </Link>
              )}
            </li>
          ))}
        </ol>
      </Card.Content>
    </Card>
  );
}
