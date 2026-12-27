// Sign in (HANDOVER §7.2 screen 1): Google, for a workspace's members and the platform admins (auth.ts). proxy.ts sends
// every page here until then, with the page asked for in ?from=. ?error= says why someone was turned away: by Auth.js as
// they signed in, or by the API since (lib/api.ts), and then they're still signed in, so it says as whom.
import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";
import { auth, googleSignIn } from "@/auth";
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
  await connection();
  const [query, session] = await Promise.all([searchParams, googleSignIn() ? auth() : null]);
  const text = (v: string | string[] | undefined) => (typeof v === "string" ? v : undefined);
  const from = text(query.from);
  // only a page of this app: a path, never another site's address
  const safe = from?.startsWith("/") && !from.startsWith("//") && !from.startsWith("/\\") ? from : undefined;
  return <SignInCard error={text(query.error)} from={safe} as={session?.user?.email ?? undefined} />;
}
