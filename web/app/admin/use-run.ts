"use client";
// A press on /admin: whether it's still going, and what went wrong with the last one.
import { useState, useTransition } from "react";
import { settle } from "@/lib/settle";
import type { ActionResult } from "@/lib/types";

export function useRun() {
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const run = (what: () => Promise<ActionResult>, then?: () => void) =>
    start(async () => {
      const r = await settle(what());
      setError(r.ok ? null : r.error);
      if (r.ok) then?.();
    });
  return { pending, error, run };
}
