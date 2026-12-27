// Server errors in the web app go under the bell (API POST /alerts; owner, 10 Dec 2026: errors shown in the app).
// An ApiError isn't sent: the API has already recorded its own failures, and a 4xx is an answer, not a fault.
import type { Instrumentation } from "next";
import { API_URL, tokenHeader } from "@/lib/api-base";

export const onRequestError: Instrumentation.onRequestError = async (error, request, context) => {
  if (process.env.NEXT_RUNTIME !== "nodejs") return;
  const e = error instanceof Error ? error : new Error(String(error));
  if (e.name === "ApiError") return;
  const where = context.routePath;
  try {
    await fetch(`${API_URL}/alerts`, {
      method: "POST",
      headers: { ...tokenHeader(), "Content-Type": "application/json" },
      body: JSON.stringify({
        key: `${where}:${e.name}`.slice(0, 200),
        title: `Page error on ${where}`.slice(0, 300),
        message: `${e.name}: ${e.message}`.slice(0, 1000),
        detail: (e.stack ?? "").slice(0, 8000),
        link: context.routeType === "render" ? request.path.slice(0, 200) : null,
      }),
      signal: AbortSignal.timeout(3000),
    });
  } catch {
    // the API is down too: nothing to record it in
  }
};
