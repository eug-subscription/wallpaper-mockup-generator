"use client";
// The top bar on every screen: a sticky glass bar with the sections, the errors bell, the theme switch and the account
// (with Google sign-in); a menu on phones. The sign-in page shows only the name and the theme switch.
import { Navbar } from "@heroui-pro/react";
import { Avatar, Dropdown, Label } from "@heroui/react";
import { signOut } from "next-auth/react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { AlertsBell } from "./alerts-bell";
import { ThemeSwitch } from "./theme-switch";

type User = { email: string; name: string | null };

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

export function AppNavbar({ user }: { user: User | null }) {
  return <Bar path={usePathname()} user={user} />;
}

// The same bar without the current section: the prerendered shell of a dynamic route (/library/[id]) has no path yet.
export function AppNavbarFallback() {
  return <Bar path={null} user={null} />;
}

function Bar({ path, user }: { path: string | null; user: User | null }) {
  const router = useRouter();
  const sections = path !== "/signin";

  return (
    <Navbar
      maxWidth="xl"
      navigate={router.push}
      className="border-b border-separator bg-background/70 backdrop-blur-(--glass-blur)"
    >
      <Navbar.Header>
        {sections && <Navbar.MenuToggle className="md:hidden" />}
        <Navbar.Brand>
          <Link href="/products/new" className="text-sm font-semibold tracking-tight">
            Mockup Generator
          </Link>
        </Navbar.Brand>
        {sections && (
          <Navbar.Content className="hidden md:flex">
            {NAV.map((n) => (
              <Navbar.Item key={n.href} href={n.href} isCurrent={isCurrent(n.href, path)}>
                {n.label}
              </Navbar.Item>
            ))}
          </Navbar.Content>
        )}
        <Navbar.Spacer />
        {sections && <AlertsBell />}
        {/* on phones it moves into the menu, so the bell and the account fit beside the name */}
        <div className={sections ? "hidden sm:block" : undefined}>
          <ThemeSwitch />
        </div>
        {user && <Account user={user} />}
      </Navbar.Header>
      <Navbar.Menu>
        {NAV.map((n) => (
          <Navbar.MenuItem key={n.href} href={n.href} isCurrent={isCurrent(n.href, path)}>
            {n.label}
          </Navbar.MenuItem>
        ))}
        <div className="flex items-center justify-between px-3 pt-4 sm:hidden">
          <span className="text-sm text-muted">Theme</span>
          <ThemeSwitch />
        </div>
      </Navbar.Menu>
    </Navbar>
  );
}

// Who's signed in, and Sign out (back to the sign-in page).
function Account({ user }: { user: User }) {
  const initial = (user.name || user.email).trim().charAt(0).toUpperCase();
  return (
    <Dropdown>
      <Dropdown.Trigger aria-label="Account" className="rounded-full">
        <Avatar size="sm">
          <Avatar.Fallback>{initial}</Avatar.Fallback>
        </Avatar>
      </Dropdown.Trigger>
      <Dropdown.Popover placement="bottom end">
        <div className="flex flex-col px-3 pt-3 pb-1">
          {user.name && <p className="text-sm font-medium">{user.name}</p>}
          <p className="text-xs text-muted">{user.email}</p>
        </div>
        <Dropdown.Menu onAction={(key) => key === "sign-out" && void signOut({ redirectTo: "/signin" })}>
          <Dropdown.Item id="sign-out" textValue="Sign out">
            <Label>Sign out</Label>
          </Dropdown.Item>
        </Dropdown.Menu>
      </Dropdown.Popover>
    </Dropdown>
  );
}
