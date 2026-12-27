// Where the app starts: New product, in the workspace that's open; for a platform admin with none open, /admin. Someone
// without access is sent to the sign-in page, which says why.
import { redirect } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";
import { api } from "@/lib/api";
import type { Me } from "@/lib/types";

export default function Home() {
  return (
    <Suspense>
      <Start />
    </Suspense>
  );
}

async function Start() {
  await connection();
  const me = await api<Me>("/me");
  redirect(me.workspace ? "/products/new" : "/admin");
  return null;
}
