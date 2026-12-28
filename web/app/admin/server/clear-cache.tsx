"use client";
// Clear cache, on /admin › Server (api/saved_twice.py): deletes the edited photos in the cache that a room has its own
// copy of. It runs in the background, so the page looks again every few seconds until it's done.
import { AlertDialog, Button } from "@heroui/react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Row } from "@/app/settings/row";
import { bytes } from "@/lib/display";
import { when } from "@/lib/product-display";
import type { ServerInfo } from "@/lib/types";
import { clearCache } from "../actions";
import { useRun } from "../use-run";

const LOOK_MS = 5_000;

export function ClearCache({ cache: { edits, clearing } }: { cache: ServerInfo["cache"] }) {
  const router = useRouter();
  const { pending, error, run } = useRun();
  const [asking, setAsking] = useState(false);
  const going = clearing?.state === "waiting" || clearing?.state === "running";
  useEffect(() => {
    if (!going) return;
    const timer = setInterval(() => router.refresh(), LOOK_MS);
    return () => clearInterval(timer);
  }, [going, router]);

  const left = clearing?.state === "done" ? clearing.kept : 0; // no room has these, so clearing again leaves them too
  const some = edits > left;
  return (
    <Row
      title="Clear cache"
      description={error ? <span className="text-danger">{error}</span> : said(edits, clearing, some)}
    >
      {(some || going) && (
        <Button size="sm" variant="danger-soft" isPending={pending || going} onPress={() => setAsking(true)}>
          {going ? "Clearing" : "Clear"}
        </Button>
      )}
      <AlertDialog.Backdrop isOpen={asking} onOpenChange={setAsking}>
        <AlertDialog.Container>
          <AlertDialog.Dialog className="sm:max-w-[420px]">
            <AlertDialog.Header>
              <AlertDialog.Icon status="danger" />
              <AlertDialog.Heading>Clear the cache?</AlertDialog.Heading>
            </AlertDialog.Header>
            <AlertDialog.Body>
              <p>
                This deletes the edited photos in the cache that a room has an identical copy of. Rooms and products stay
                as they are, and preparing a room again is still free. A photo that leaves the library and comes back is
                paid for again, about $0.15.
              </p>
            </AlertDialog.Body>
            <AlertDialog.Footer>
              <Button slot="close" variant="tertiary">
                Cancel
              </Button>
              <Button slot="close" variant="danger" onPress={() => run(clearCache)}>
                Clear cache
              </Button>
            </AlertDialog.Footer>
          </AlertDialog.Dialog>
        </AlertDialog.Container>
      </AlertDialog.Backdrop>
    </Row>
  );
}

function said(edits: number, clearing: ServerInfo["cache"]["clearing"], some: boolean): string {
  switch (clearing?.state) {
    case "waiting":
      return "Waiting its turn: a room that’s being prepared finishes first.";
    case "running":
      return "Comparing each photo with the rooms’ own copies. It can take several minutes; you can leave this page.";
    case "failed":
      return "It didn’t finish: Errors says why. Only photos a room has too were deleted, so you can press it again.";
    case "done":
      if (!some) {
        const kept = clearing.kept > 0 ? ` ${bytes(clearing.kept)} stayed, as no room has a copy.` : "";
        return `${bytes(clearing.freed)} cleared on ${when(clearing.at)}.${kept}`;
      }
  }
  return some
    ? `The cache has ${bytes(edits)} of edited photos. Those that a room has its own copy of can go.`
    : "Nothing to clear: each room keeps its own edited photos.";
}
