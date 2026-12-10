"use client";
import { Popover, Tooltip } from "@heroui/react";
import { type ReactNode, useSyncExternalStore } from "react";

const HOVER = "(hover: hover)";
const canHover = {
  subscribe(onChange: () => void) {
    const q = window.matchMedia(HOVER);
    q.addEventListener("change", onChange);
    return () => q.removeEventListener("change", onChange);
  },
  now: () => window.matchMedia(HOVER).matches,
};

// A tooltip on something that isn't a button (a chip, an icon), reachable by keyboard through Tooltip.Trigger.
// A touch screen has no hover, so there the same text opens with a tap, in a popover.
export function Hover({ tip, label, children }: { tip: ReactNode; label: string; children: ReactNode }) {
  const hover = useSyncExternalStore(canHover.subscribe, canHover.now, () => true);
  if (!hover)
    return (
      <Popover>
        <Popover.Trigger aria-label={label} className="inline-flex rounded-full">
          {children}
        </Popover.Trigger>
        <Popover.Content className="max-w-xs">
          <Popover.Dialog className="p-2.5 text-sm break-normal">{tip}</Popover.Dialog>
        </Popover.Content>
      </Popover>
    );
  return (
    <Tooltip delay={300}>
      <Tooltip.Trigger aria-label={label} className="inline-flex rounded-full">
        {children}
      </Tooltip.Trigger>
      {/* whole words: the tooltip's own wrapping breaks anywhere, which suits only short labels */}
      <Tooltip.Content className="max-w-xs break-normal">{tip}</Tooltip.Content>
    </Tooltip>
  );
}
