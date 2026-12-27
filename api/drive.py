"""Read-only Google Drive client for the service account.

The token is requested with the drive.readonly scope, so this client cannot write, move or delete
anything in Drive (CLAUDE.md non-negotiable 3). Saving outputs uses a separate OAuth connection
(HANDOVER §9, Phase 4).
"""

import base64
import json
import logging
import time
from pathlib import Path

import httpx
from google.auth import crypt, jwt

from api.settings import Settings

SCOPE = "https://www.googleapis.com/auth/drive.readonly"
API = "https://www.googleapis.com/drive/v3"
FOLDER_MIME = "application/vnd.google-apps.folder"
FILE_FIELDS = "id, name, mimeType, md5Checksum, modifiedTime, size, imageMediaMetadata(width, height)"
RETRY_STATUS = {429, 500, 502, 503, 504}
ATTEMPTS = 4

log = logging.getLogger(__name__)


def load_service_account(settings: Settings) -> dict:
    """The service-account key, from GOOGLE_SA_JSON_B64 (production) or the key file (local)."""
    b64 = settings.google_sa_json_b64.get_secret_value()
    if b64:
        return json.loads(base64.b64decode(b64))
    path = Path(settings.google_application_credentials)
    if not path.is_file():
        raise FileNotFoundError("the key of the account that reads library folders isn't on the server")
    return json.loads(path.read_text())


class DriveReader:
    def __init__(self, service_account: dict, client: httpx.Client | None = None):
        self._sa = service_account
        self._client = client or httpx.Client(timeout=httpx.Timeout(30.0, connect=10.0))
        self._token: str | None = None
        self._token_expires = 0.0

    @property
    def email(self) -> str:
        return self._sa["client_email"]

    def _access_token(self) -> str:
        if self._token and time.time() < self._token_expires - 60:
            return self._token
        now = int(time.time())
        signer = crypt.RSASigner.from_service_account_info(self._sa)
        claims = {"iss": self.email, "scope": SCOPE, "aud": self._sa["token_uri"], "iat": now, "exp": now + 3600}
        r = self._request(
            "POST",
            self._sa["token_uri"],
            auth=False,
            data={
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": jwt.encode(signer, claims).decode(),
            },
        )
        body = r.json()
        self._token = body["access_token"]
        self._token_expires = now + float(body.get("expires_in", 3600))
        return self._token

    def _request(self, method: str, url: str, *, auth: bool = True, **kwargs) -> httpx.Response:
        """One call with retries on network errors, 429 and 5xx. Logs method, path, status and time only."""
        path = httpx.URL(url).path
        for attempt in range(1, ATTEMPTS + 1):
            headers = {"Authorization": f"Bearer {self._access_token()}"} if auth else {}
            t0 = time.perf_counter()
            try:
                r = self._client.request(method, url, headers=headers, **kwargs)
            except httpx.TransportError as e:
                log.warning("drive %s %s failed (%s), attempt %d", method, path, type(e).__name__, attempt)
                if attempt == ATTEMPTS:
                    raise
            else:
                log.info("drive %s %s -> %d in %.2f s", method, path, r.status_code, time.perf_counter() - t0)
                if r.status_code not in RETRY_STATUS or attempt == ATTEMPTS:
                    r.raise_for_status()
                    return r
            time.sleep(2 ** (attempt - 1))
        raise AssertionError("unreachable")

    def download(self, file_id: str) -> bytes:
        """A file's bytes (read-only scope: this can't change anything in Drive)."""
        return self._request("GET", f"{API}/files/{file_id}", params={"alt": "media"}).content

    def folder(self, folder_id: str) -> dict | None:
        """A folder's id and name, or None when it isn't shared with this account (Drive says 404, as for none)."""
        params = {"fields": "id, name, mimeType, trashed", "supportsAllDrives": "true"}
        try:
            return self._request("GET", f"{API}/files/{folder_id}", params=params).json()
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return None
            raise

    def list_files(self, folder_id: str, recursive: bool = True) -> list[dict]:
        """All files under a folder (not folders themselves). Each gets a 'path' relative to the folder."""
        files: list[dict] = []
        pending = [(folder_id, "")]
        while pending:
            parent, prefix = pending.pop()
            page_token = None
            while True:
                params = {
                    "q": f"'{parent}' in parents and trashed = false",
                    "fields": f"nextPageToken, files({FILE_FIELDS})",
                    "pageSize": 1000,
                    "orderBy": "name",
                    "supportsAllDrives": "true",
                    "includeItemsFromAllDrives": "true",
                }
                if page_token:
                    params["pageToken"] = page_token
                body = self._request("GET", f"{API}/files", params=params).json()
                for f in body.get("files", []):
                    if f["mimeType"] == FOLDER_MIME:
                        if recursive:
                            pending.append((f["id"], f"{prefix}{f['name']}/"))
                    else:
                        files.append({**f, "path": prefix + f["name"]})
                page_token = body.get("nextPageToken")
                if not page_token:
                    break
        return sorted(files, key=lambda f: f["path"].lower())
