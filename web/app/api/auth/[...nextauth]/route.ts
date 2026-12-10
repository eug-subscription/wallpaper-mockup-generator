// Auth.js's own routes: Google's redirect lands on /api/auth/callback/google (auth.ts).
import { handlers } from "@/auth";

export const { GET, POST } = handlers;
