// Google sign-in (Auth.js, HANDOVER §9): the members of a workspace and the platform admins get in, and it's the API
// that knows them (api/workspaces.py): asked here as someone signs in, and again by itself on every request, so an
// address taken out is refused at its next click. On while AUTH_SECRET and the Google client are set; until then
// proxy.ts keeps the password. Auth.js reads its env when the server starts; the check below reads it on every call.
import NextAuth from "next-auth";
import Google from "next-auth/providers/google";
import { API_URL, tokenHeader } from "@/lib/api-base";

export function googleSignIn(): boolean {
  return !!(process.env.AUTH_SECRET && process.env.AUTH_GOOGLE_ID && process.env.AUTH_GOOGLE_SECRET);
}

// Why an address may not come in, as the sign-in page's ?error=, or null when it may.
async function refused(email: string): Promise<string | null> {
  try {
    const res = await fetch(`${API_URL}/me`, {
      headers: { ...tokenHeader(), "X-User-Email": email },
      cache: "no-store",
      signal: AbortSignal.timeout(10_000),
    });
    if (res.ok) return null;
    return res.headers.get("x-refused") === "paused" ? "paused" : res.status === 403 ? "AccessDenied" : "unavailable";
  } catch {
    return "unavailable";
  }
}

export const { handlers, auth } = NextAuth({
  providers: [Google], // AUTH_GOOGLE_ID and AUTH_GOOGLE_SECRET, the client Connect Drive uses
  pages: { signIn: "/signin", error: "/signin" },
  callbacks: {
    signIn: async ({ profile }) => {
      if (profile?.email_verified !== true || !profile.email) return false; // Google says whether it checked the address
      const why = await refused(profile.email);
      return why ? `/signin?error=${why}` : true;
    },
  },
});
