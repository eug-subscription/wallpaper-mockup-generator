// HTTP basic auth for the whole app until Google sign-in (moved out of Phase 4 by the owner, 9 Dec 2026). WEB_PASSWORD empty = open (local only).
import { timingSafeEqual } from "node:crypto";
import { NextResponse, type NextRequest } from "next/server";

function same(a: string, b: string): boolean {
  const x = Buffer.from(a);
  const y = Buffer.from(b);
  return x.length === y.length && timingSafeEqual(x, y);
}

export function proxy(request: NextRequest) {
  const password = process.env.WEB_PASSWORD;
  if (!password) return NextResponse.next();
  const header = request.headers.get("authorization") ?? "";
  if (header.startsWith("Basic ")) {
    const decoded = Buffer.from(header.slice(6), "base64").toString();
    const given = decoded.slice(decoded.indexOf(":") + 1); // any user name
    if (same(given, password)) return NextResponse.next();
  }
  return new NextResponse("Sign-in required", {
    status: 401,
    headers: { "WWW-Authenticate": 'Basic realm="Mockup Generator", charset="UTF-8"' },
  });
}

export const config = {
  matcher: ["/((?!healthz).*)"], // the container health check stays open
};
