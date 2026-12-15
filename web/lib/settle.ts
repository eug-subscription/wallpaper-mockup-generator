// A button's answer from the server, or a readable error when none arrives. The app restarting for a deploy, or a
// dropped connection, loses the answer; unhandled, React then replaces the whole page with "This page couldn't load",
// though the press has usually worked (owner, 15 Dec 2026: Save in the fixer).
const LOST = "The app didn’t answer. It may still have worked: reload the page to check before trying again.";

export async function settle<T>(answer: Promise<T>): Promise<T | { ok: false; error: string }> {
  try {
    return await answer;
  } catch {
    return { ok: false, error: LOST };
  }
}
