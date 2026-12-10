// Sign in (HANDOVER §7.2 screen 1): Google, for the ADMIN_EMAILS accounts only (auth.ts). proxy.ts sends every page
// here until then, with the page asked for in ?from=; Auth.js comes back with ?error= when Google or the list said no.
import type { Metadata } from "next";
import { Suspense } from "react";
import { SignInCard } from "./sign-in-card";

export const metadata: Metadata = { title: "Sign in · Mockup Generator" };

export default function SignInPage({ searchParams }: PageProps<"/signin">) {
  return (
    <main className="flex min-h-[calc(100dvh-4rem)] items-center justify-center px-6 pb-16">
      <Suspense fallback={<SignInCard />}>
        <SignInFromQuery searchParams={searchParams} />
      </Suspense>
    </main>
  );
}

async function SignInFromQuery({ searchParams }: Pick<PageProps<"/signin">, "searchParams">) {
  const query = await searchParams;
  const text = (v: string | string[] | undefined) => (typeof v === "string" ? v : undefined);
  const from = text(query.from);
  // only a page of this app: a path, never another site's address
  const safe = from?.startsWith("/") && !from.startsWith("//") && !from.startsWith("/\\") ? from : undefined;
  return <SignInCard error={text(query.error)} from={safe} />;
}
