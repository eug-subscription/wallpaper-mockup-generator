"use client";
// Connect Drive (OAuth drive.file, as the Funky Design account) and pick the output folder in Google Picker.
import { Button, Card } from "@heroui/react";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import type { DriveStatus } from "@/lib/types";
import { disconnect, pickerToken, setFolder } from "./actions";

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

export function DriveCard({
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
  const configured = drive.configured && canConnect;

  const pick = () =>
    start(async () => {
      setError(null);
      if (!pickerKey || !appId) {
        setError("GOOGLE_PICKER_API_KEY and GOOGLE_CLOUD_PROJECT_NUMBER are not set.");
        return;
      }
      const t = await pickerToken();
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
              const r = await setFolder(doc.id);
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

  return (
    <Card>
      <Card.Header>
        <Card.Title>Google Drive</Card.Title>
        <Card.Description>
          Approved images are saved to one folder in Drive, as the account you connect here. The app can only add new
          files and folders there; it never changes or deletes anything.
        </Card.Description>
      </Card.Header>
      <Card.Content className="flex flex-col gap-4 text-sm">
        {!configured && (
          <p className="text-warning">
            Google isn&apos;t set up yet: the OAuth client and encryption key are missing (HANDOVER §11, step 12).
          </p>
        )}
        {drive.connected ? (
          <div className="flex flex-col gap-1">
            <p>
              Connected as <b>{drive.email || "the Google account"}</b>
              {drive.connected_by ? ` (by ${drive.connected_by})` : ""}.
            </p>
            <p>
              Output folder:{" "}
              {drive.folder_id ? (
                <a
                  href={`https://drive.google.com/drive/folders/${drive.folder_id}`}
                  target="_blank"
                  rel="noreferrer"
                  className="font-medium text-accent"
                >
                  {drive.folder_name}
                </a>
              ) : (
                <span className="text-warning">not picked yet</span>
              )}
            </p>
          </div>
        ) : (
          <p>Not connected. Sign in as the Funky Design account, then pick “Auto-Generated Designs + Mockups”.</p>
        )}
        {justConnected && drive.connected && !drive.folder_id && (
          <p className="font-medium">Connected. Now pick the output folder.</p>
        )}
        {error && <p className="text-danger">{error}</p>}
        <div className="flex flex-wrap gap-3">
          {drive.connected && (
            <Button isPending={pending} onPress={pick} variant={drive.folder_id ? "secondary" : "primary"}>
              {drive.folder_id ? "Change folder" : "Pick the output folder"}
            </Button>
          )}
          {configured && (
            <a
              href="/api/drive/connect"
              className="inline-flex items-center rounded-full border border-separator px-4 py-2 font-medium"
            >
              {drive.connected ? "Reconnect" : "Connect Drive"}
            </a>
          )}
          {drive.connected && (
            <Button
              variant="ghost"
              isPending={pending}
              onPress={() =>
                start(async () => {
                  const r = await disconnect();
                  setError(r.ok ? null : r.error);
                  router.refresh();
                })
              }
            >
              Disconnect
            </Button>
          )}
        </div>
      </Card.Content>
    </Card>
  );
}
