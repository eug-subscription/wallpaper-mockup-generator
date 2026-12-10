import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";
import { auth, googleSignIn } from "@/auth";
import { THEME_SCRIPT } from "@/lib/theme";
import { AppNavbar, AppNavbarFallback } from "./app-navbar";
import "./globals.css";

export const metadata: Metadata = {
  title: "Mockup Generator",
  description: "Room mockups for Funky Designs wallpapers",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    // the theme script sets <html>'s class before React hydrates
    <html lang="en-GB" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body>
        <Suspense fallback={<AppNavbarFallback />}>
          <Navbar />
        </Suspense>
        {children}
      </body>
    </html>
  );
}

// The bar with the signed-in account (Google sign-in, auth.ts). Read per request: a build would fix it without one.
async function Navbar() {
  await connection();
  const user = googleSignIn() ? (await auth())?.user : null;
  return <AppNavbar user={user?.email ? { email: user.email, name: user.name ?? null } : null} />;
}
