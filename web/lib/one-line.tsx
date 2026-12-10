"use client";
import { Tooltip } from "@heroui/react";
import { useEffect, useRef, useState } from "react";

// One line of text, with the whole of it on hover when it doesn't fit.
export function OneLine({ text, className = "" }: { text: string; className?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const [clipped, setClipped] = useState(false);
  useEffect(() => {
    const box = ref.current;
    if (!box) return;
    // The box is watched, not the line: the line is swapped for one inside a tooltip once it's clipped, and an
    // observer left on the old line reads it as 0 px wide, which would switch the tooltip off again.
    const ro = new ResizeObserver(() => {
      const line = box.querySelector("p");
      if (line) setClipped(line.scrollWidth > line.clientWidth);
    });
    ro.observe(box);
    return () => ro.disconnect();
  }, [text]);
  const line = <p className={`truncate ${className}`}>{text}</p>;
  return (
    <div ref={ref} className="min-w-0">
      {clipped ? (
        <Tooltip delay={300}>
          <Tooltip.Trigger aria-label={text} className="block min-w-0">
            {line}
          </Tooltip.Trigger>
          <Tooltip.Content className="max-w-md wrap-anywhere">{text}</Tooltip.Content>
        </Tooltip>
      ) : (
        line
      )}
    </div>
  );
}
