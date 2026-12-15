"use client";
// Settings › Google Drive: connect Drive (OAuth drive.file, as the Funky Design account), pick the output folder in
// Google Picker, reconnect or disconnect.
import { ArrowUpRightFromSquare, ChevronDown } from "@gravity-ui/icons";
import { AlertDialog, Button, Chip, Dropdown, Label, Separator } from "@heroui/react";
import { ItemCard } from "@heroui-pro/react";
import { buttonVariants } from "@heroui/styles";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { day } from "@/lib/product-display";
import { settle } from "@/lib/settle";
import type { DriveStatus } from "@/lib/types";
import { disconnect, pickerToken, setFolder } from "./actions";
import { Section } from "./section";

// Just the parts of Google's Picker API used here (https://developers.google.com/drive/picker).
type PickerData = { action: string; docs?: { id: string; name: string }[] };
type PickerBuilder = {
  addView(v: unknown): PickerBuilder;
  setOAuthToken(t: string): PickerBuilder;
  setDeveloperKey(k: string): PickerBuilder;
  setAppId(id: string): PickerBuilder;
  setTitle(t: string): PickerBuilder;
  setCallback(cb: (d: PickerData) => void): PickerBuilder;
  build(): { setVisible(v: boolean): void };
};
type DocsView = {
  setIncludeFolders(v: boolean): DocsView;
  setSelectFolderEnabled(v: boolean): DocsView;
  setMimeTypes(m: string): DocsView;
};
type GoogleNS = {
  picker: {
    DocsView: new (viewId: string) => DocsView;
    PickerBuilder: new () => PickerBuilder;
    ViewId: { FOLDERS: string };
    Action: { PICKED: string };
  };
};
type Gapi = { load(name: string, cb: () => void): void };
declare global {
  interface Window {
    gapi?: Gapi;
    google?: GoogleNS;
  }
}

function loadPicker(): Promise<GoogleNS> {
  return new Promise((resolve, reject) => {
    const ready = () => window.gapi!.load("picker", () => resolve(window.google!));
    if (window.gapi) return ready();
    const s = document.createElement("script");
    s.src = "https://apis.google.com/js/api.js";
    s.onload = ready;
    s.onerror = () => reject(new Error("Google Picker didn't load."));
    document.head.appendChild(s);
  });
}

export function DriveSection({
  drive,
  pickerKey,
  appId,
  canConnect,
  justConnected,
  error: initialError,
}: {
  drive: DriveStatus;
  pickerKey: string;
  appId: string;
  canConnect: boolean;
  justConnected: boolean;
  error: string | null;
}) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(initialError);
  const [asking, setAsking] = useState(false);
  const configured = drive.configured && canConnect;
  const CONNECT = "/api/drive/connect"; // a route handler that sends the browser to Google's consent screen

  const pick = () =>
    start(async () => {
      setError(null);
      if (!pickerKey || !appId) {
        setError("GOOGLE_PICKER_API_KEY and GOOGLE_CLOUD_PROJECT_NUMBER are not set.");
        return;
      }
      const t = await settle(pickerToken());
      if (!t.ok) return setError(t.error);
      try {
        const google = await loadPicker();
        const view = new google.picker.DocsView(google.picker.ViewId.FOLDERS)
          .setIncludeFolders(true)
          .setSelectFolderEnabled(true)
          .setMimeTypes("application/vnd.google-apps.folder");
        new google.picker.PickerBuilder()
          .addView(view)
          .setOAuthToken(t.token)
          .setDeveloperKey(pickerKey)
          .setAppId(appId)
          .setTitle("Pick “Auto-Generated Designs + Mockups”")
          .setCallback((data) => {
            const doc = data.docs?.[0];
            if (data.action !== google.picker.Action.PICKED || !doc) return;
            start(async () => {
              const r = await settle(setFolder(doc.id));
              setError(r.ok ? null : r.error);
              router.replace("/settings");
            });
          })
          .build()
          .setVisible(true);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Google Picker failed.");
      }
    });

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
                  ? "Sign in as the Funky Design account, then pick “Auto-Generated Designs + Mockups”."
                  : "Google isn’t set up yet: the OAuth client and encryption key are missing (HANDOVER §11, step 12)."}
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
                <ItemCard.Description>Connected {by.filter(Boolean).join(" ")}</ItemCard.Description>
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
                    const r = await settle(disconnect());
                    setError(r.ok ? null : r.error);
                    router.refresh();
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
