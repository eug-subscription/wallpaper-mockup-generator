"use client";
// The top bar on every screen: a sticky glass bar with the workspace's name, the sections, the errors bell, the theme
// switch and the account (with Google sign-in); a menu on phones. A platform admin opens another workspace from its name,
// and has only that and /admin until one is open. The sign-in page shows only the app's name and the theme switch.
import { Navbar } from "@heroui-pro/react";
import { Check, ChevronDown } from "@gravity-ui/icons";
import { Avatar, Button, Chip, Dropdown, Label } from "@heroui/react";
import { signOut } from "next-auth/react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useTransition } from "react";
import { settle } from "@/lib/settle";
import { StaleTab, startAfresh, useOwn } from "@/lib/tab";
import type { Me } from "@/lib/types";
import { openWorkspace } from "./admin/actions";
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

export function AppNavbar({ user, me }: { user: User | null; me: Me | null }) {
  // the bar is drawn first, so it's what says which workspace this tab was opened in
  useOwn(me?.workspace?.tag ?? null);
  return (
    <>
      <Bar path={usePathname()} user={user} me={me} />
      <StaleTab />
    </>
  );
}

// The same bar without the current section: the prerendered shell of a dynamic route (/library/[id]) has no path yet.
export function AppNavbarFallback() {
  return <Bar path={null} user={null} me={undefined} />;
}

// `me`: undefined while it isn't known yet; null for someone with no access.
function Bar({ path, user, me }: { path: string | null; user: User | null; me: Me | null | undefined }) {
  const router = useRouter();
  const sections = path !== "/signin" && (me === undefined || !!me?.workspace);
  const signedIn = path !== "/signin" && !!me;

  return (
    <Navbar
      maxWidth="xl"
      navigate={router.push}
      className="border-b border-separator bg-background/70 backdrop-blur-(--glass-blur)"
    >
      <Navbar.Header>
        {sections && <Navbar.MenuToggle className="md:hidden" />}
        <Navbar.Brand>
          <Link
            href="/"
            // on phones the workspace's name takes its place
            className={`text-sm font-semibold tracking-tight ${signedIn ? "max-sm:hidden" : ""}`}
          >
            Mockup Generator
          </Link>
        </Navbar.Brand>
        {signedIn && <Workspace me={me} />}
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
        {signedIn && me.workspace && <AlertsBell tab={me.workspace.tag} />}
        {/* on phones it moves into the menu, so the bell and the account fit beside the name */}
        <div className={sections ? "hidden sm:block" : undefined}>
          <ThemeSwitch />
        </div>
        {user && <Account user={user} />}
      </Navbar.Header>
      <Navbar.Menu>
        {sections &&
          NAV.map((n) => (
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

// The workspace's name. For a platform admin, which one is open, and the others to open instead: the browser then loads
// the app afresh, as nothing of the one before may stay. A dot says that something went wrong that no workspace caused,
// such as low disk space: its bell doesn't show those, /admin does.
function Workspace({ me }: { me: Me }) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const name = me.workspace?.name;
  const errors = me.errors ?? 0;
  if (!me.admin)
    return (
      // set apart from the sections beside it: it isn't one
      <span className="flex min-w-0 items-center gap-2 text-sm font-medium sm:me-3">
        <span aria-hidden className="text-muted max-sm:hidden">
          /
        </span>
        <span className="truncate">{name}</span>
      </span>
    );
  const choose = (key: string) => {
    if (key === "all") return router.push("/admin");
    if (key === me.workspace?.tag) return;
    start(async () => {
      const r = await settle(openWorkspace(key));
      if (r.ok) startAfresh();
    });
  };
  return (
    <Dropdown>
      <Button size="sm" variant="secondary" isPending={pending} className="min-w-0 max-w-44 sm:max-w-60">
        <span className="truncate">{name ?? "Open a workspace"}</span>
        {errors > 0 && <span role="img" aria-label="New server errors" className="size-2 shrink-0 rounded-full bg-danger" />}
        <ChevronDown className="size-3 shrink-0" />
      </Button>
      <Dropdown.Popover placement="bottom start">
        <Dropdown.Menu aria-label="Workspaces" onAction={(key) => choose(String(key))}>
          {[
            ...(me.workspaces ?? []).map((w) => (
              <Dropdown.Item key={w.tag} id={w.tag} textValue={w.name}>
                <Label>{w.name}</Label>
                {w.tag === me.workspace?.tag && <Check aria-label="Open now" className="ms-auto size-4" />}
              </Dropdown.Item>
            )),
            <Dropdown.Item key="all" id="all" textValue="All workspaces" className="border-t border-separator">
              <Label>All workspaces</Label>
              {errors > 0 && (
                <Chip size="sm" variant="soft" color="danger" className="ms-auto tabular-nums">
                  {errors} new
                </Chip>
              )}
            </Dropdown.Item>,
          ]}
        </Dropdown.Menu>
      </Dropdown.Popover>
    </Dropdown>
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
