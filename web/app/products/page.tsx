// History (HANDOVER §7.2 screen 5): every product, as a list or a grid, with search and filters.
import { Spinner } from "@heroui/react";
import { buttonVariants } from "@heroui/styles";
import { cookies } from "next/headers";
import Link from "next/link";
import { connection } from "next/server";
import { Suspense } from "react";
import { api } from "@/lib/api";
import { InWorkspace } from "@/lib/in-workspace";
import { PRODUCTS_VIEW_COOKIE } from "@/lib/product-display";
import type { ProductSummary } from "@/lib/types";
import { ProductsView } from "./products-view";

export default function ProductsPage({ searchParams }: PageProps<"/products">) {
  return (
    <main className="mx-auto flex w-full max-w-7xl flex-col gap-8 px-6 pt-10 pb-16">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight">Products</h1>
          <p className="text-sm text-muted">Every design run through the app, newest first.</p>
        </div>
        <Link href="/products/new" className={buttonVariants()}>
          New product
        </Link>
      </header>
      <Suspense fallback={<Spinner className="m-12" />}>
        <ProductsData searchParams={searchParams} />
      </Suspense>
    </main>
  );
}

async function ProductsData({ searchParams }: Pick<PageProps<"/products">, "searchParams">) {
  await connection();
  const [params, jar, { products }] = await Promise.all([
    searchParams,
    cookies(),
    api<{ products: ProductSummary[] }>("/products"),
  ]);
  const text = (v: string | string[] | undefined) => (typeof v === "string" ? v : "");
  return (
    <InWorkspace>
      <ProductsView
        products={products}
        initialView={jar.get(PRODUCTS_VIEW_COOKIE)?.value === "grid" ? "grid" : "list"}
        initial={{ tab: text(params.tab), kind: text(params.kind), q: text(params.q) }}
      />
    </InWorkspace>
  );
}
