"use client";
// Light, dark or system, in the top bar. The choice is kept in localStorage (lib/theme.ts).
import { Display, Moon, Sun } from "@gravity-ui/icons";
import { Segment } from "@heroui-pro/react";
import { Tooltip } from "@heroui/react";
import { useEffect, useSyncExternalStore } from "react";
import { THEME_KEY, applyTheme, type ThemeMode } from "@/lib/theme";

const MODES = [
  { id: "light", label: "Light", Icon: Sun },
  { id: "dark", label: "Dark", Icon: Moon },
  { id: "system", label: "System", Icon: Display },
] as const;

const listeners = new Set<() => void>();

function subscribe(onChange: () => void) {
  listeners.add(onChange);
  window.addEventListener("storage", onChange); // another tab changed it
  return () => {
    listeners.delete(onChange);
    window.removeEventListener("storage", onChange);
  };
}

const read = () => (localStorage.getItem(THEME_KEY) as ThemeMode | null) ?? "system";

export function ThemeSwitch() {
  const mode = useSyncExternalStore(subscribe, read, () => null);

  useEffect(() => {
    if (!mode) return;
    applyTheme(mode);
    if (mode !== "system") return;
    const media = matchMedia("(prefers-color-scheme: dark)");
    const follow = () => applyTheme("system");
    media.addEventListener("change", follow);
    return () => media.removeEventListener("change", follow);
  }, [mode]);

  const choose = (next: ThemeMode) => {
    localStorage.setItem(THEME_KEY, next);
    listeners.forEach((l) => l());
  };

  return (
    <Segment
      aria-label="Theme"
      size="sm"
      selectedKey={mode ?? "system"}
      onSelectionChange={(key) => choose(String(key) as ThemeMode)}
    >
      {MODES.map(({ id, label, Icon }) => (
        // a React Aria button is the tooltip's trigger itself: Tooltip.Trigger would add a second tab stop
        <Tooltip key={id}>
          <Segment.Item id={id} aria-label={label} className="size-7 px-0">
            <Icon />
          </Segment.Item>
          <Tooltip.Content>{label}</Tooltip.Content>
        </Tooltip>
      ))}
    </Segment>
  );
}
