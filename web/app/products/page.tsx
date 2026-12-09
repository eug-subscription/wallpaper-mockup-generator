// History (HANDOVER §7.2 screen 5): past products with a link to each Drive folder.
import { Card, Chip, Spinner } from "@heroui/react";
import Link from "next/link";
import { connection } from "next/server";
import { Suspense } from "react";
import { api } from "@/lib/api";
import { PRODUCT_COLOR, PRODUCT_LABEL, when } from "@/lib/product-display";
import type { ProductSummary } from "@/lib/types";

export default function ProductsPage() {
  return (
    <main className="mx-auto flex w-full max-w-7xl flex-col gap-8 px-6 pt-10 pb-16">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight">Products</h1>
          <p className="text-sm text-muted">Every design run through the app, newest first.</p>
        </div>
        <Link href="/products/new" className="text-sm font-medium text-accent">
          New product
        </Link>
      </header>
      <Suspense fallback={<Spinner className="m-12" />}>
        <ProductList />
      </Suspense>
    </main>
  );
}

async function ProductList() {
  await connection();
  const { products } = await api<{ products: ProductSummary[] }>("/products");
  if (products.length === 0) {
    return (
      <div className="flex flex-col items-center gap-1 rounded-3xl bg-surface-secondary px-6 py-16 text-center">
        <p className="font-medium">No products yet</p>
        <p className="text-sm text-muted">Start with New product.</p>
      </div>
    );
  }
  return (
    <Card className="overflow-x-auto p-0">
      <table className="w-full text-sm">
        <thead className="text-left text-muted">
          <tr className="border-b border-separator">
            <th className="px-4 py-3 font-medium">Product</th>
            <th className="px-4 py-3 font-medium">Kind</th>
            <th className="px-4 py-3 font-medium">Status</th>
            <th className="px-4 py-3 font-medium">Approved</th>
            <th className="px-4 py-3 font-medium">Created</th>
            <th className="px-4 py-3 font-medium">Drive</th>
          </tr>
        </thead>
        <tbody>
          {products.map((p) => (
            <tr key={p.id} className="border-b border-separator last:border-0">
              <td className="px-4 py-3">
                <Link href={`/products/${p.id}`} className="font-medium">
                  {p.sku} – {p.name}
                </Link>
              </td>
              <td className="px-4 py-3 capitalize">{p.kind}</td>
              <td className="px-4 py-3">
                <Chip size="sm" variant="soft" color={PRODUCT_COLOR[p.status]}>
                  {PRODUCT_LABEL[p.status]}
                </Chip>
              </td>
              <td className="px-4 py-3 tabular-nums">
                {p.approved} of {p.slots}
              </td>
              <td className="px-4 py-3 text-muted">
                {when(p.created_at)} · {p.created_by}
              </td>
              <td className="px-4 py-3">
                {p.drive_url ? (
                  <a href={p.drive_url} target="_blank" rel="noreferrer" className="text-accent">
                    {p.drive_folder}
                  </a>
                ) : (
                  <span className="text-muted">—</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}
