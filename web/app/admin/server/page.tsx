// /admin › Server: the live version, the AI models and the disk space, the same for every workspace and shown to none.
import { Spinner } from "@heroui/react";
import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";
import type { ServerInfo } from "@/lib/types";
import { adminApi, AdminShell } from "../shell";
import { ServerView } from "./server-view";

export const metadata: Metadata = { title: "Server · Mockup Generator" };

export default function AdminServerPage() {
  return (
    <Suspense fallback={<Spinner className="m-12" />}>
      <ServerData />
    </Suspense>
  );
}

async function ServerData() {
  await connection();
  const server = await adminApi<ServerInfo>("/admin/server");
  return (
    <AdminShell tab="server">
      <ServerView server={server} />
    </AdminShell>
  );
}
