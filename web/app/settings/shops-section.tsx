"use client";
// Settings › Shops: the names the workspace sells under on Etsy and Shopify. They're shown beside its images, and a
// Shopify draft's text never says them.
import { Input } from "@heroui/react";
import { useState, useTransition } from "react";
import { settle } from "@/lib/settle";
import { useTab } from "@/lib/tab";
import type { AppSettings } from "@/lib/types";
import { setShopName } from "./actions";
import { Row, rows } from "./row";
import { Section } from "./section";

export function ShopsSection({ settings }: { settings: AppSettings }) {
  return (
    <Section title="Shops" description="The names you sell under. Leave one empty if you don’t sell there.">
      {rows([
        <NameRow key="etsy" shop="etsy" label="Etsy" initial={settings.etsy_shop_name} />,
        <NameRow key="shopify" shop="shopify" label="Shopify" initial={settings.shopify_shop_name} />,
      ])}
    </Section>
  );
}

// Saved as the field loses focus, or on Enter.
function NameRow({ shop, label, initial }: { shop: "etsy" | "shopify"; label: string; initial: string }) {
  const tab = useTab();
  const [saved, setSaved] = useState(initial);
  const [value, setValue] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  const [, start] = useTransition();
  const save = () => {
    const name = value.trim();
    if (name === saved) return;
    start(async () => {
      const r = await settle(setShopName(tab, shop, name));
      setError(r.ok ? null : r.error);
      if (r.ok) setSaved(name);
    });
  };
  return (
    <Row title={label} description={error && <span className="text-danger">{error}</span>}>
      <Input
        aria-label={`${label} shop name`}
        variant="secondary"
        placeholder="Shop name"
        maxLength={200}
        value={value}
        onChange={(e) => setValue(e.target.value)}
        onBlur={save}
        onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
        className="w-40 sm:w-64"
      />
    </Row>
  );
}
