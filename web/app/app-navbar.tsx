"use client";
// The top bar on every screen: a sticky glass bar with the sections and the theme switch; a menu on phones.
import { Navbar } from "@heroui-pro/react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ThemeSwitch } from "./theme-switch";

const NAV = [
  { href: "/products/new", label: "New product" },
  { href: "/products", label: "Products" },
  { href: "/library", label: "Library" },
  { href: "/costs", label: "Costs" },
  { href: "/settings", label: "Settings" },
];

// /products/12 is under Products; /products/new is its own section.
function isCurrent(href: string, path: string | null): boolean {
  if (path === null) return false;
  if (path === href) return true;
  if (href === "/products") return path.startsWith("/products/") && !path.startsWith("/products/new");
  return path.startsWith(`${href}/`);
}

export function AppNavbar() {
  return <Bar path={usePathname()} />;
}

// The same bar without the current section: the prerendered shell of a dynamic route (/library/[id]) has no path yet.
export function AppNavbarFallback() {
  return <Bar path={null} />;
}

function Bar({ path }: { path: string | null }) {
  const router = useRouter();

  return (
    <Navbar
      maxWidth="xl"
      navigate={router.push}
      className="border-b border-separator bg-background/70 backdrop-blur-(--glass-blur)"
    >
      <Navbar.Header>
        <Navbar.MenuToggle className="md:hidden" />
        <Navbar.Brand>
          <Link href="/products/new" className="text-sm font-semibold tracking-tight">
            Mockup Generator
          </Link>
        </Navbar.Brand>
        <Navbar.Content className="hidden md:flex">
          {NAV.map((n) => (
            <Navbar.Item key={n.href} href={n.href} isCurrent={isCurrent(n.href, path)}>
              {n.label}
            </Navbar.Item>
          ))}
        </Navbar.Content>
        <Navbar.Spacer />
        <ThemeSwitch />
      </Navbar.Header>
      <Navbar.Menu>
        {NAV.map((n) => (
          <Navbar.MenuItem key={n.href} href={n.href} isCurrent={isCurrent(n.href, path)}>
            {n.label}
          </Navbar.MenuItem>
        ))}
      </Navbar.Menu>
    </Navbar>
  );
}
