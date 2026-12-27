// Google's folder picker, in the browser: just the parts of its API used here
// (https://developers.google.com/workspace/drive/picker). It shows the account's own folders and those shared with it.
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

export type PickerKeys = { pickerKey: string; appId: string };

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

// Opens the picker; `picked` gets the folder's ID if one is chosen.
export async function pickFolder(
  { pickerKey, appId }: PickerKeys,
  token: string,
  title: string,
  picked: (folderId: string) => void,
): Promise<void> {
  const google = await loadPicker();
  const view = new google.picker.DocsView(google.picker.ViewId.FOLDERS)
    .setIncludeFolders(true)
    .setSelectFolderEnabled(true)
    .setMimeTypes("application/vnd.google-apps.folder");
  new google.picker.PickerBuilder()
    .addView(view)
    .setOAuthToken(token)
    .setDeveloperKey(pickerKey)
    .setAppId(appId)
    .setTitle(title)
    .setCallback((data) => {
      const doc = data.docs?.[0];
      if (data.action === google.picker.Action.PICKED && doc) picked(doc.id);
    })
    .build()
    .setVisible(true);
}
