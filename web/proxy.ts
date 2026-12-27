// Who gets in. With Google sign-in set up (auth.ts), whoever has signed in: whether they still have access is the API's
// to say, on each request it gets, so it isn't asked here for every image. A page sends anyone else to /signin, which
// always opens: a session lasts 30 days, and someone whose access has ended would go round in circles. Without it, HTTP basic auth with WEB_PASSWORD as before (empty = open, local only), so a deploy before the sign-in
// values are on the server keeps the password.
import { timingSafeEqual } from "node:crypto";
import type { NextAuthRequest } from "next-auth";
import { NextResponse, type NextFetchEvent, type NextRequest } from "next/server";
import { auth, googleSignIn } from "@/auth";

function same(a: string, b: string): boolean {
  const x = Buffer.from(a);
  const y = Buffer.from(b);
  return x.length === y.length && timingSafeEqual(x, y);
}

function password(request: NextRequest) {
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

// typed with the event, so TypeScript takes Auth.js's middleware form, not its route-handler one
type SignedInCheck = (request: NextAuthRequest, event: NextFetchEvent) => Response;

const signInRules: SignedInCheck = (request) => {
  const { pathname, search } = request.nextUrl;
  // Auth.js's own routes, and the sign-in page
  if (pathname.startsWith("/api/auth/") || pathname === "/signin") return NextResponse.next();
  if (request.auth?.user?.email) return NextResponse.next();
  if (request.method !== "GET") return new NextResponse("Sign-in required", { status: 401 });
  const to = new URL("/signin", request.nextUrl);
  if (pathname !== "/") to.searchParams.set("from", pathname + search);
  return NextResponse.redirect(to);
};

const google = auth(signInRules);

export function proxy(request: NextRequest, event: NextFetchEvent) {
  return googleSignIn() ? google(request, event) : password(request);
}

export const config = {
  // the container health check, Next's static files and the tab icon stay open (the sign-in page needs them too)
  matcher: ["/((?!healthz|_next/static|_next/image|favicon.ico|icon.png).*)"],
};
