"use client";
import { Row, rows } from "@/app/settings/row";
import { Section } from "@/app/settings/section";
import { modelName } from "@/lib/display";
import { when } from "@/lib/product-display";
import type { ServerInfo } from "@/lib/types";

// with a no-break space, so a size never wraps between its number and unit
function bytes(n: number): string {
  if (n >= 1e9) return `${(n / 1e9).toFixed(1)}\u00a0GB`;
  if (n >= 1e6) return `${Math.round(n / 1e6)}\u00a0MB`;
  return `${Math.max(1, Math.round(n / 1e3))}\u00a0KB`;
}

const PROVIDER: Record<string, string> = { kie: "kie.ai", google: "Google" };

export function ServerView({ server: { version, ai, disk } }: { server: ServerInfo }) {
  const provider = PROVIDER[ai.provider] ?? ai.provider;
  const chat = (models: string[]) =>
    [provider, ...models.slice(1).map((m) => `then ${modelName(m)} if it fails`)].join(" · ");
  const used = Object.values(disk.folders).reduce((a, b) => a + b, 0);
  const folders = Object.entries(disk.folders)
    .filter(([, n]) => n > 0)
    .sort((a, b) => b[1] - a[1]);
  return (
    <>
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">Server</h1>
        <p className="text-sm text-muted">What every workspace runs on. None of them sees this.</p>
      </header>
      <Section title="Version">
        <Row
          title="Live version"
          description={
            version.commit ? `Running since ${when(version.started_at)}` : "The server can’t read which commit it runs."
          }
        >
          {version.commit && <code className="font-mono">{version.commit.slice(0, 7)}</code>}
        </Row>
      </Section>
      <Section title="AI models">
        {rows([
          <Row key="vision" title="Describing and matching" description={chat(ai.vision)}>
            {ai.vision[0] && modelName(ai.vision[0])}
          </Row>,
          <Row key="copy" title="Writing the Shopify text" description={chat(ai.copy)}>
            {ai.copy[0] && modelName(ai.copy[0])}
          </Row>,
          <Row key="image" title="Room edits" description={`${provider} · clean walls, upscales and wall masks`}>
            {modelName(ai.image)}
          </Row>,
          <Row key="masks" title="Finding walls, people and pets" description="fal.ai">
            {modelName(ai.masks.split("/")[1] ?? ai.masks)}
          </Row>,
        ])}
      </Section>
      <Section title="Disk space" description={`The app uses ${bytes(used)} of ${bytes(disk.total)}.`}>
        {rows([
          <Row key="free" title="Free">
            {bytes(disk.free)}
          </Row>,
          ...folders.map(([name, n]) => (
            <Row key={name} title={`${name.charAt(0).toUpperCase()}${name.slice(1).replaceAll("_", " ")}`}>
              {bytes(n)}
            </Row>
          )),
        ])}
      </Section>
    </>
  );
}
