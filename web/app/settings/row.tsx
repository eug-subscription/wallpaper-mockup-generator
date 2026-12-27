"use client";
// A row of a Settings section: a title and description, with what it's set to, or its control, at the right.
import { Separator } from "@heroui/react";
import { ItemCard } from "@heroui-pro/react";
import type { ReactNode } from "react";

export function Row({
  title,
  description,
  children,
  icon,
}: {
  title: ReactNode;
  description?: ReactNode;
  children?: ReactNode;
  icon?: ReactNode;
}) {
  return (
    <ItemCard>
      {icon && <ItemCard.Icon className="text-xs font-medium tabular-nums">{icon}</ItemCard.Icon>}
      <ItemCard.Content>
        <ItemCard.Title className="whitespace-normal">{title}</ItemCard.Title>
        {description && <ItemCard.Description className="whitespace-normal">{description}</ItemCard.Description>}
      </ItemCard.Content>
      {children && <ItemCard.Action className="text-sm tabular-nums">{children}</ItemCard.Action>}
    </ItemCard>
  );
}

// Rows with a line between them.
export function rows(items: ReactNode[]): ReactNode[] {
  return items.flatMap((item, i) => (i ? [<Separator key={`s${i}`} />, item] : [item]));
}
