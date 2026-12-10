"use client";
// A Settings section: a small title and description above one glass panel of rows (Pro ItemCard rows, with a
// Separator between them), and an optional note below it.
import { ItemCardGroup } from "@heroui-pro/react";
import type { ReactNode } from "react";

export function Section({
  title,
  description,
  note,
  children,
}: {
  title: string;
  description?: ReactNode;
  note?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="flex flex-col gap-2">
      <div className="px-1.5">
        <h2 className="text-sm font-semibold">{title}</h2>
        {description && <p className="mt-0.5 text-sm text-muted">{description}</p>}
      </div>
      <ItemCardGroup>{children}</ItemCardGroup>
      {note && <div className="px-1.5 text-sm empty:hidden">{note}</div>}
    </section>
  );
}
