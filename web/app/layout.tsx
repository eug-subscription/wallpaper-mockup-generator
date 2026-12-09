import type { Metadata } from "next";
import { Suspense } from "react";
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
          <AppNavbar />
        </Suspense>
        {children}
      </body>
    </html>
  );
}
