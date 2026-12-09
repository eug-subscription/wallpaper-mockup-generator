// Light and dark mode with HeroUI Pro's glass theme: <html> carries "light glass-light" or "dark glass-dark".
// The choice (light, dark or system) is kept in localStorage; system follows the OS.
export type ThemeMode = "light" | "dark" | "system";
export const THEME_KEY = "theme";

export function applyTheme(mode: ThemeMode): void {
  const dark = mode === "dark" || (mode === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
  const root = document.documentElement;
  root.classList.remove("light", "dark", "glass-light", "glass-dark");
  root.classList.add(dark ? "dark" : "light", dark ? "glass-dark" : "glass-light");
  root.style.colorScheme = dark ? "dark" : "light";
}

// The same as applyTheme, inlined in <head> so the first paint already has the right mode.
export const THEME_SCRIPT = `(function(){try{var m=localStorage.getItem("${THEME_KEY}")||"system";var d=m==="dark"||(m==="system"&&matchMedia("(prefers-color-scheme: dark)").matches);var r=document.documentElement;r.classList.remove("light","dark","glass-light","glass-dark");r.classList.add(d?"dark":"light",d?"glass-dark":"glass-light");r.style.colorScheme=d?"dark":"light"}catch(e){}})()`;
