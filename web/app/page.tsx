import { Card, Chip } from "@heroui/react";
import { connection } from "next/server";
import { Suspense } from "react";

// Placeholder until Phase 4. The web app reaches the API server-side only (HANDOVER §4.3).
async function ApiStatus() {
  await connection();
  const apiUrl = process.env.API_URL ?? "http://localhost:8000";
  let ok = false;
  try {
    const res = await fetch(`${apiUrl}/health`, { cache: "no-store", signal: AbortSignal.timeout(3000) });
    ok = res.ok;
  } catch {
    ok = false;
  }
  return <Chip color={ok ? "success" : "danger"}>{ok ? "API connected" : "API not reachable"}</Chip>;
}

export default function Home() {
  return (
    <main className="flex min-h-screen items-center justify-center p-6">
      <Card className="w-full max-w-md">
        <Card.Header>
          <Card.Title>Mockup Generator</Card.Title>
          <Card.Description>Phase 0 scaffold. Upload and review arrive in Phase 4.</Card.Description>
        </Card.Header>
        <Card.Content>
          <Suspense fallback={<Chip>Checking API…</Chip>}>
            <ApiStatus />
          </Suspense>
        </Card.Content>
      </Card>
    </main>
  );
}
