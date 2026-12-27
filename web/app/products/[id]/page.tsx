// Progress and review (HANDOVER §7.2 screens 3 and 4) for one product.
import { Spinner } from "@heroui/react";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";
import { api, ApiError } from "@/lib/api";
import { InWorkspace } from "@/lib/in-workspace";
import type { DriveStatus, ProductDetail } from "@/lib/types";
import { ReviewView } from "./review-view";

export default function ProductPage({ params }: PageProps<"/products/[id]">) {
  return (
    <Suspense fallback={<Spinner className="m-12" />}>
      <ProductData params={params} />
    </Suspense>
  );
}

async function ProductData({ params }: Pick<PageProps<"/products/[id]">, "params">) {
  await connection();
  const { id } = await params;
  if (!/^\d+$/.test(id)) notFound();
  const [product, drive] = await Promise.all([
    api<ProductDetail>(`/products/${id}`).catch((e) => {
      if (e instanceof ApiError && e.status === 404) notFound();
      throw e;
    }),
    api<DriveStatus>("/drive"),
  ]);
  return (
    <InWorkspace>
      <ReviewView product={product} drive={drive} />
    </InWorkspace>
  );
}
