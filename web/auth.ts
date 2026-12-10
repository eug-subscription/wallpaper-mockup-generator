// Google sign-in (Auth.js, HANDOVER §9): only the addresses in ADMIN_EMAILS get in, and they can do everything (owner,
// 10 Dec 2026: one account, no roles). On while AUTH_SECRET and the Google client are set; until then proxy.ts keeps
// the password. Auth.js reads its env when the server starts; the two checks below read it on every call.
import NextAuth from "next-auth";
import Google from "next-auth/providers/google";

export function googleSignIn(): boolean {
  return !!(process.env.AUTH_SECRET && process.env.AUTH_GOOGLE_ID && process.env.AUTH_GOOGLE_SECRET);
}

export function isAllowed(email: string | null | undefined): boolean {
  if (!email) return false;
  const allowed = (process.env.ADMIN_EMAILS ?? "").split(",").map((e) => e.trim().toLowerCase());
  return allowed.includes(email.trim().toLowerCase());
}

export const { handlers, auth } = NextAuth({
  providers: [Google], // AUTH_GOOGLE_ID and AUTH_GOOGLE_SECRET, the client Connect Drive uses
  pages: { signIn: "/signin", error: "/signin" },
  callbacks: {
    // Google says whether it checked the address; a refusal comes back to /signin?error=AccessDenied
    signIn: ({ profile }) => profile?.email_verified === true && isAllowed(profile.email),
  },
});
