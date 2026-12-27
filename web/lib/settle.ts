// A button's answer from the server, or a readable error when none arrives. The app restarting for a deploy, or a
// dropped connection, loses the answer; unhandled, React then replaces the whole page with "This page couldn't load",
// though the press has usually worked (owner, 15 Dec 2026: Save in the fixer).
import { markStale } from "./tab";
import type { Failed } from "./types";

const LOST = "The app didn’t answer. It may still have worked: reload the page to check before trying again.";

export async function settle<T extends { ok: boolean }>(answer: Promise<T>): Promise<T | Failed> {
  try {
    const r = await answer;
    const failed: Partial<Failed> = r.ok ? {} : (r as unknown as Failed);
    if (failed.stale) markStale(); // another workspace is open now: the page mustn't refresh into it
    if (failed.to) window.location.assign(failed.to); // access has ended: to the sign-in page, which says why
    return r;
  } catch {
    return { ok: false, error: LOST };
  }
}
