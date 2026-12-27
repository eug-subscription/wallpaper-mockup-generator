import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";
import { auth, googleSignIn } from "@/auth";
import { whoami } from "@/lib/api";
import { THEME_SCRIPT } from "@/lib/theme";
import { AppNavbar, AppNavbarFallback } from "./app-navbar";
import "./globals.css";

export const metadata: Metadata = {
  title: "Mockup Generator",
  description: "Room mockups for wallpaper designs",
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

// The bar with the signed-in account (Google sign-in, auth.ts) and the workspace it works in. Read per request: a build
// would fix it without one. Someone whose access has ended still gets the bar, without the sections: it's on the sign-in
// page too.
async function Navbar() {
  await connection();
  const [session, me] = await Promise.all([googleSignIn() ? auth() : null, whoami()]);
  const user = session?.user;
  return <AppNavbar user={user?.email ? { email: user.email, name: user.name ?? null } : null} me={me} />;
}
