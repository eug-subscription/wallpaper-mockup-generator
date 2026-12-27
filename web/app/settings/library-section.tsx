"use client";
// Settings › Library: the Drive folder the room photos come from (api/library_folder.py). It's picked with the
// workspace's own Google account, shared with the app's address so the photos can be read, then checked. The first one
// becomes the library there and then; one that replaces a library only once the shop confirms, as the prepared mockups
// that aren't in it are deleted.
import { ArrowUpRightFromSquare, Check, Copy } from "@gravity-ui/icons";
import { AlertDialog, Button, Separator, Tooltip } from "@heroui/react";
import { ItemCard } from "@heroui-pro/react";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { prepCost } from "@/lib/display";
import type { PickerKeys } from "@/lib/picker";
import { settle } from "@/lib/settle";
import { useTab } from "@/lib/tab";
import type { DriveFolder, FolderCheck, LibraryFolder } from "@/lib/types";
import { checkLibrary, confirmLibrary, forgetPicked, pickLibrary } from "./actions";
import { Row } from "./row";
import { Section } from "./section";
import { useFolderPick } from "./use-folder-pick";

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

// "112 photos in For murals, 80 in For patterns"; Universal only when it has some
function found(c: FolderCheck): string {
  const counts = Object.entries(c.photos).filter(([sub, n]) => n > 0 || sub !== "Universal");
  return counts.map(([sub, n], i) => `${i ? n : plural(n, "photo")} in “${sub}”`).join(", ");
}

function FolderLink({ folder }: { folder: DriveFolder }) {
  return (
    <a
      href={`https://drive.google.com/drive/folders/${folder.id}`}
      target="_blank"
      rel="noreferrer"
      className="mt-0.5 inline-flex w-fit max-w-full items-center gap-1 text-xs text-muted hover:text-foreground"
    >
      <span className="truncate">{folder.name ?? "Open in Drive"}</span>
      <ArrowUpRightFromSquare className="size-3 shrink-0" />
    </a>
  );
}

export function LibrarySection({
  library,
  connected,
  keys,
}: {
  library: LibraryFolder;
  connected: boolean;
  keys: PickerKeys;
}) {
  const router = useRouter();
  const tab = useTab();
  const [pending, start] = useTransition();
  const { pick, picking, error: pickError, setError } = useFolderPick(keys, "Pick the library folder", pickLibrary);
  const [checked, setChecked] = useState<FolderCheck | null>(null);
  const [asking, setAsking] = useState(false);
  const { folder, new_folder: waiting, robot } = library;
  // what Check said, for as long as it's about the folder shown
  const about = checked && checked.folder.id === (waiting ?? folder)?.id ? checked : null;
  const toConfirm = about?.waiting && !about.switched ? about : null;

  const done = (r: { ok: true; data: FolderCheck } | { ok: false; error: string; stale?: boolean }) => {
    setError(r.ok ? null : r.error);
    setChecked(r.ok ? r.data : null);
    if (r.ok) router.refresh();
  };
  const check = () => start(async () => done(await settle(checkLibrary(tab))));
  const confirm = (c: FolderCheck) =>
    start(async () => done(await settle(confirmLibrary(tab, c.folder.id, c.leaving))));
  const forget = () =>
    start(async () => {
      const r = await settle(forgetPicked(tab));
      setError(r.ok ? null : r.error);
      setChecked(null);
    });

  const subfolders = "“For murals”, “For patterns” and, for rooms that suit both, “Universal”";
  return (
    <>
      <Section
        title="Library"
        description={`Your room photos come from this Google Drive folder. Inside it, keep them in ${subfolders}. The app only reads it.`}
        note={
          <>
            {pickError && <p className="text-danger">{pickError}</p>}
            {about && (
              <div className="flex flex-col gap-1">
                <p className="font-medium">
                  {found(about)}.
                  {about.switched && " It’s your library now: the photos show under Library in a few minutes."}
                </p>
                {about.outside > 0 && (
                  <p className="text-warning">
                    {plural(about.outside, "photo")} outside those folders won’t be used: move{" "}
                    {about.outside === 1 ? "it" : "them"} into one of them.
                  </p>
                )}
              </div>
            )}
          </>
        }
      >
        {folder ? (
          <ItemCard>
            <ItemCard.Content>
              <ItemCard.Title>Library folder</ItemCard.Title>
              <FolderLink folder={folder} />
            </ItemCard.Content>
            {!waiting && (
              <ItemCard.Action className="flex gap-2">
                <Button size="sm" variant="outline" isPending={pending} onPress={check}>
                  Check
                </Button>
                <Button size="sm" variant="outline" isPending={picking} isDisabled={!connected} onPress={pick}>
                  Change
                </Button>
              </ItemCard.Action>
            )}
          </ItemCard>
        ) : (
          !waiting && (
            <ItemCard>
              <ItemCard.Content>
                <ItemCard.Title>Library folder</ItemCard.Title>
                <ItemCard.Description className="whitespace-normal text-warning">
                  {connected ? "Not picked yet" : "Connect Google Drive first, then pick it"}
                </ItemCard.Description>
              </ItemCard.Content>
              <ItemCard.Action>
                <Button size="sm" isPending={picking} isDisabled={!connected} onPress={pick}>
                  Pick folder
                </Button>
              </ItemCard.Action>
            </ItemCard>
          )
        )}
        {waiting && (
          <>
            {folder && <Separator />}
            <ItemCard>
              <ItemCard.Content>
                <ItemCard.Title>{folder ? "New library folder" : "Library folder"}</ItemCard.Title>
                <FolderLink folder={waiting} />
                <ItemCard.Description className="mt-1 whitespace-normal">
                  {toConfirm
                    ? "Checked, and not in use yet."
                    : `${folder ? "Not in use yet. " : ""}Share it in Drive with the address below as Viewer, then press Check.`}
                </ItemCard.Description>
              </ItemCard.Content>
              <ItemCard.Action className="flex gap-2">
                <Button size="sm" variant="ghost" isDisabled={pending} onPress={forget}>
                  Cancel
                </Button>
                {toConfirm ? (
                  <Button size="sm" isPending={pending} onPress={() => setAsking(true)}>
                    Use this folder
                  </Button>
                ) : (
                  <Button size="sm" isPending={pending} onPress={check}>
                    Check
                  </Button>
                )}
              </ItemCard.Action>
            </ItemCard>
          </>
        )}
        <Separator />
        <Row
          title="Share it with"
          description={
            robot ? (
              <span className="break-all text-foreground">{robot}</span>
            ) : (
              "The app’s own Google account isn’t set up on the server yet."
            )
          }
        >
          {robot && <CopyButton text={robot} />}
        </Row>
      </Section>

      <AlertDialog.Backdrop isOpen={asking && !!toConfirm} onOpenChange={setAsking}>
        <AlertDialog.Container>
          <AlertDialog.Dialog className="sm:max-w-[460px]">
            <AlertDialog.Header>
              <AlertDialog.Icon status={toConfirm?.leaving ? "danger" : "warning"} />
              <AlertDialog.Heading>Change the library folder?</AlertDialog.Heading>
            </AlertDialog.Header>
            <AlertDialog.Body>
              {toConfirm && (
                <p>
                  {found(toConfirm)}.{" "}
                  {toConfirm.leaving
                    ? `${toConfirm.leaving} of your ${plural(toConfirm.prepared, "prepared mockup")} ${
                        toConfirm.leaving === 1 ? "isn’t" : "aren’t"
                      } in it and will be deleted from the app. Preparing ${
                        toConfirm.leaving === 1 ? "it" : "them"
                      } again would cost about ${prepCost(toConfirm.leaving)}.`
                    : "Every mockup you’ve prepared is in it, so none is lost."}{" "}
                  Nothing in Drive changes.
                </p>
              )}
            </AlertDialog.Body>
            <AlertDialog.Footer>
              <Button slot="close" variant="tertiary">
                Cancel
              </Button>
              <Button
                slot="close"
                variant={toConfirm?.leaving ? "danger" : "primary"}
                onPress={() => toConfirm && confirm(toConfirm)}
              >
                {toConfirm?.leaving ? `Change and delete ${toConfirm.leaving}` : "Change"}
              </Button>
            </AlertDialog.Footer>
          </AlertDialog.Dialog>
        </AlertDialog.Container>
      </AlertDialog.Backdrop>
    </>
  );
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    await navigator.clipboard.writeText(text).then(
      () => setCopied(true),
      () => setCopied(false),
    );
    setTimeout(() => setCopied(false), 2000);
  };
  return (
    <Tooltip>
      <Button size="sm" variant="outline" onPress={copy}>
        {copied ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
        {copied ? "Copied" : "Copy"}
      </Button>
      <Tooltip.Content>Copy the address</Tooltip.Content>
    </Tooltip>
  );
}
