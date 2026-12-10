// Who gets in. With Google sign-in set up (auth.ts), the ADMIN_EMAILS accounts; a page sends anyone else to /signin.
// Without it, HTTP basic auth with WEB_PASSWORD as before (empty = open, local only), so a deploy before the sign-in
// values are on the server keeps the password.
import { timingSafeEqual } from "node:crypto";
import type { NextAuthRequest } from "next-auth";
import { NextResponse, type NextFetchEvent, type NextRequest } from "next/server";
import { auth, googleSignIn, isAllowed } from "@/auth";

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
  if (pathname.startsWith("/api/auth/")) return NextResponse.next(); // Auth.js's own routes
  // checked on every request too, so an address taken out of ADMIN_EMAILS loses access at once
  const signedIn = isAllowed(request.auth?.user?.email);
  if (pathname === "/signin") {
    return signedIn ? NextResponse.redirect(new URL("/", request.nextUrl)) : NextResponse.next();
  }
  if (signedIn) return NextResponse.next();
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
