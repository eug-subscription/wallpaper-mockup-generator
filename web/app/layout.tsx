import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "Mockup Generator",
  description: "Room mockups for Funky Designs wallpapers",
};

const NAV = [
  { href: "/products/new", label: "New product" },
  { href: "/products", label: "Products" },
  { href: "/library", label: "Library" },
  { href: "/settings", label: "Settings" },
];

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en-GB">
      <body>
        <nav className="border-b border-separator">
          <div className="mx-auto flex w-full max-w-7xl items-center gap-6 px-6 py-3 text-sm">
            <Link href="/products/new" className="font-semibold tracking-tight">
              Mockup Generator
            </Link>
            {NAV.map((n) => (
              <Link key={n.href} href={n.href} className="text-muted hover:text-foreground">
                {n.label}
              </Link>
            ))}
          </div>
        </nav>
        {children}
      </body>
    </html>
  );
}
