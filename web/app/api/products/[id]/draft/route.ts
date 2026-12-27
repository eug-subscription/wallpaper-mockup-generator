// Asks the API to look whether the product's finished Shopify draft is still in the shop (a read): the product page
// calls it as it opens and when its tab is shown again. A route and not a Server Action, as those wait for each other,
// and Approve mustn't wait for Shopify. ?w= is the workspace the page was opened in.
import { NextResponse } from "next/server";
import { apiRaw } from "@/lib/api";

export async function POST(request: Request, { params }: RouteContext<"/api/products/[id]/draft">) {
  const { id } = await params;
  if (!/^\d+$/.test(id)) return NextResponse.json({ changed: false }, { status: 404 });
  const tab = new URL(request.url).searchParams.get("w") ?? "";
  const res = await apiRaw(`/products/${id}/shopify/look`, { method: "POST", tab }).catch(() => null);
  const body = res?.ok ? ((await res.json().catch(() => ({}))) as { changed?: boolean }) : {};
  return NextResponse.json({ changed: body.changed === true });
}
