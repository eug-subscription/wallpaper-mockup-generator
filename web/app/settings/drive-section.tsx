"use client";
// Settings › Google Drive: connect Drive (OAuth drive.file, as the workspace's own Google account), pick the output
// folder in Google Picker, reconnect or disconnect.
import { ArrowUpRightFromSquare, ChevronDown } from "@gravity-ui/icons";
import { AlertDialog, Button, Chip, Dropdown, Label, Separator } from "@heroui/react";
import { ItemCard } from "@heroui-pro/react";
import { buttonVariants } from "@heroui/styles";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { day } from "@/lib/product-display";
import type { PickerKeys } from "@/lib/picker";
import { settle } from "@/lib/settle";
import { useTab } from "@/lib/tab";
import type { DriveStatus } from "@/lib/types";
import { disconnect, setFolder } from "./actions";
import { Section } from "./section";
import { useFolderPick } from "./use-folder-pick";

export function DriveSection({
  drive,
  keys,
  canConnect,
  justConnected,
  error: initialError,
}: {
  drive: DriveStatus;
  keys: PickerKeys;
  canConnect: boolean;
  justConnected: boolean;
  error: string | null;
}) {
  const router = useRouter();
  const tab = useTab();
  const [disconnecting, start] = useTransition();
  const { pick, picking, error: pickError, setError } = useFolderPick(keys, "Pick the output folder", setFolder);
  const error = pickError ?? initialError;
  const pending = disconnecting || picking;
  const [asking, setAsking] = useState(false);
  const configured = drive.configured && canConnect;
  // a route handler that sends the browser to Google's consent screen, for this page's workspace
  const CONNECT = `/api/drive/connect?w=${encodeURIComponent(tab)}`;

  const by = [drive.connected_by && `by ${drive.connected_by}`, drive.connected_at && `on ${day(drive.connected_at)}`];
  return (
    <>
      <Section
        title="Google Drive"
        description="Approved images are saved here, as this account. The app only adds files and folders; it never changes or deletes anything."
        note={
          <>
            {justConnected && drive.connected && !drive.folder_id && (
              <p className="font-medium">Connected. Now pick the output folder.</p>
            )}
            {error && <p className="text-danger">{error}</p>}
          </>
        }
      >
        {!drive.connected ? (
          <ItemCard>
            <ItemCard.Content>
              <ItemCard.Title>Not connected</ItemCard.Title>
              <ItemCard.Description className="whitespace-normal">
                {configured
                  ? "Sign in with the Google account whose Drive finished products go to, then pick a folder for them."
                  : "Google isn’t set up on the server yet."}
              </ItemCard.Description>
            </ItemCard.Content>
            {configured && (
              <ItemCard.Action>
                <a href={CONNECT} className={buttonVariants({ size: "sm" })}>
                  Connect Drive
                </a>
              </ItemCard.Action>
            )}
          </ItemCard>
        ) : (
          <>
            <ItemCard>
              <ItemCard.Content>
                <ItemCard.Title>{drive.email || "The Google account"}</ItemCard.Title>
                <ItemCard.Description className="wrap-anywhere whitespace-normal">Connected {by.filter(Boolean).join(" ")}</ItemCard.Description>
              </ItemCard.Content>
              <ItemCard.Action className="flex items-center gap-3">
                <Chip size="sm" variant="soft" color="success" className="max-sm:hidden">
                  Connected
                </Chip>
                <Dropdown>
                  <Button size="sm" variant="outline" isPending={pending}>
                    Manage
                    <ChevronDown className="size-3" />
                  </Button>
                  <Dropdown.Popover placement="bottom end">
                    <Dropdown.Menu onAction={(key) => key === "disconnect" && setAsking(true)}>
                      {configured && (
                        <Dropdown.Item id="reconnect" textValue="Reconnect" href={CONNECT}>
                          <Label>Reconnect</Label>
                        </Dropdown.Item>
                      )}
                      <Dropdown.Item id="disconnect" textValue="Disconnect" variant="danger">
                        <Label>Disconnect</Label>
                      </Dropdown.Item>
                    </Dropdown.Menu>
                  </Dropdown.Popover>
                </Dropdown>
              </ItemCard.Action>
            </ItemCard>
            <Separator />
            <ItemCard>
              <ItemCard.Content>
                <ItemCard.Title>Output folder</ItemCard.Title>
                {drive.folder_id ? (
                  <a
                    href={`https://drive.google.com/drive/folders/${drive.folder_id}`}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-0.5 inline-flex w-fit max-w-full items-center gap-1 text-xs text-muted hover:text-foreground"
                  >
                    <span className="truncate">{drive.folder_name}</span>
                    <ArrowUpRightFromSquare className="size-3 shrink-0" />
                  </a>
                ) : (
                  <ItemCard.Description className="text-warning">Not picked yet</ItemCard.Description>
                )}
              </ItemCard.Content>
              <ItemCard.Action>
                <Button size="sm" variant={drive.folder_id ? "outline" : "primary"} isPending={pending} onPress={pick}>
                  {drive.folder_id ? "Change" : "Pick folder"}
                </Button>
              </ItemCard.Action>
            </ItemCard>
          </>
        )}
      </Section>
      <AlertDialog.Backdrop isOpen={asking} onOpenChange={setAsking}>
        <AlertDialog.Container>
          <AlertDialog.Dialog className="sm:max-w-[420px]">
            <AlertDialog.Header>
              <AlertDialog.Icon status="danger" />
              <AlertDialog.Heading>Disconnect Google Drive?</AlertDialog.Heading>
            </AlertDialog.Header>
            <AlertDialog.Body>
              <p>Save to Drive stops working until you connect again. Nothing in Drive changes.</p>
            </AlertDialog.Body>
            <AlertDialog.Footer>
              <Button slot="close" variant="tertiary">
                Cancel
              </Button>
              <Button
                slot="close"
                variant="danger"
                onPress={() =>
                  start(async () => {
                    const r = await settle(disconnect(tab));
                    setError(r.ok ? null : r.error);
                    if (r.ok || !r.stale) router.refresh();
                  })
                }
              >
                Disconnect
              </Button>
            </AlertDialog.Footer>
          </AlertDialog.Dialog>
        </AlertDialog.Container>
      </AlertDialog.Backdrop>
    </>
  );
}
