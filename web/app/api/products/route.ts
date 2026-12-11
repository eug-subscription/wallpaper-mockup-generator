// New product upload: the browser posts the form here; the design file goes to the API as uploaded (raw bytes),
// with the other fields in the query. Large files need proxyClientMaxBodySize in next.config.ts.
import { NextResponse } from "next/server";
import { apiRaw } from "@/lib/api";

export async function POST(request: Request) {
  let form: FormData;
  try {
    form = await request.formData();
  } catch {
    // cut short on the way: over the proxy's limit (next.config.ts), or the connection dropped
    const error = "The upload didn't arrive whole. The design must be 200 MB or less; try again.";
    return NextResponse.json({ error }, { status: 413 });
  }
  const file = form.get("file");
  if (!(file instanceof File) || file.size === 0) {
    return NextResponse.json({ error: "Choose a design file." }, { status: 400 });
  }
  const params = new URLSearchParams({
    kind: String(form.get("kind") ?? ""),
    sku: String(form.get("sku") ?? ""),
    name: String(form.get("name") ?? ""),
    filename: file.name,
  });
  const repeat = form.get("repeat_in");
  if (repeat) params.set("repeat_in", String(repeat));
  const rotation = form.get("rotation"); // degrees clockwise: the API turns the design, the file stays as it is
  if (rotation) params.set("rotation", String(rotation));
  const res = await apiRaw(`/products?${params}`, {
    method: "POST",
    body: await file.arrayBuffer(),
    headers: { "Content-Type": "application/octet-stream" },
  });
  const body = (await res.json().catch(() => ({}))) as { id?: number; detail?: unknown };
  if (!res.ok) {
    const error = typeof body.detail === "string" ? body.detail : `The API answered ${res.status}.`;
    return NextResponse.json({ error }, { status: res.status });
  }
  return NextResponse.json({ id: body.id });
}
