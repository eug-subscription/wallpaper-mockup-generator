"""Saving to Drive as the workspace's own Google account (HANDOVER §9): the one-off OAuth connection with the
`drive.file` scope, and the writer that uses it.

The writer can only create folders and upload new files: it has no update, move or delete, so nothing in Drive is
ever overwritten or removed (CLAUDE.md non-negotiable 3). `drive.file` reaches only what this app created, plus the
folders picked in Google Picker (not what's inside those). The refresh token is stored encrypted (APP_ENCRYPTION_KEY)
and is never logged; requests are logged with method, path, status and time only.
"""

import base64
import json
import logging
import secrets
import time

import httpx
from cryptography.fernet import Fernet, InvalidToken

TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/drive/v3"
UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"
DRIVE_FILE = "https://www.googleapis.com/auth/drive.file"
SCOPES = f"openid email {DRIVE_FILE}"
FOLDER_MIME = "application/vnd.google-apps.folder"
ATTEMPTS = 4

log = logging.getLogger(__name__)


class DriveWriteError(Exception):
    """A connection or save step failed; the message is safe to show (no tokens). `status`: what Drive answered."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def encrypt(key: str, token: str) -> str:
    if not key:
        raise DriveWriteError("APP_ENCRYPTION_KEY is not set")
    return Fernet(key.encode()).encrypt(token.encode()).decode()


def decrypt(key: str, token_enc: str) -> str:
    if not key:
        raise DriveWriteError("APP_ENCRYPTION_KEY is not set")
    try:
        return Fernet(key.encode()).decrypt(token_enc.encode()).decode()
    except InvalidToken as e:
        raise DriveWriteError("the stored Drive token can't be read with this APP_ENCRYPTION_KEY: connect again") from e


def _email_from_id_token(id_token: str) -> str:
    """The account's email from the ID token Google's token endpoint returned to us directly over TLS."""
    payload = id_token.split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    return claims.get("email", "")


def exchange_code(
    client_id: str, client_secret: str, code: str, redirect_uri: str, client: httpx.Client | None = None
) -> dict:
    """The OAuth code from Google's redirect -> {refresh_token, access_token, email}. Fails unless the account
    granted the Drive scope (Google lets people untick it) and Google returned a refresh token."""
    if not client_id or not client_secret:
        raise DriveWriteError("AUTH_GOOGLE_ID and AUTH_GOOGLE_SECRET are not set")
    http = client or httpx.Client(timeout=30)
    r = http.post(
        TOKEN_URL,
        data={
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        },
    )
    log.info("drive oauth exchange -> %d", r.status_code)
    if r.status_code != 200:
        raise DriveWriteError(f"Google refused the sign-in code ({r.status_code}): try Connect Drive again")
    body = r.json()
    if DRIVE_FILE not in body.get("scope", "").split():
        raise DriveWriteError("Drive access wasn't granted: tick the Google Drive box on Google's consent screen")
    if not body.get("refresh_token"):
        raise DriveWriteError("Google returned no refresh token: try Connect Drive again")
    return {
        "refresh_token": body["refresh_token"],
        "access_token": body["access_token"],
        "email": _email_from_id_token(body.get("id_token", "")) if body.get("id_token") else "",
    }


class DriveWriter:
    def __init__(self, client_id: str, client_secret: str, refresh_token: str, client: httpx.Client | None = None):
        self._id, self._secret, self._refresh = client_id, client_secret, refresh_token
        self._client = client or httpx.Client(timeout=httpx.Timeout(120.0, connect=10.0))
        self._token: str | None = None
        self._expires = 0.0

    def access_token(self) -> tuple[str, int]:
        """A short-lived access token (and seconds left), refreshed when needed. Also used by Google Picker."""
        if not self._token or time.time() >= self._expires - 60:
            r = self._client.post(
                TOKEN_URL,
                data={
                    "client_id": self._id,
                    "client_secret": self._secret,
                    "refresh_token": self._refresh,
                    "grant_type": "refresh_token",
                },
            )
            log.info("drive token refresh -> %d", r.status_code)
            if r.status_code != 200:
                raise DriveWriteError(f"Drive access was refused ({r.status_code}): connect Drive again in Settings")
            body = r.json()
            self._token, self._expires = body["access_token"], time.time() + float(body.get("expires_in", 3600))
        return self._token, int(self._expires - time.time())

    def _request(
        self, method: str, url: str, *, safe_to_retry: bool, extra_headers: dict | None = None, **kwargs
    ) -> httpx.Response:
        """One call. Reads retry on network errors, 429 and 5xx; creates retry only on 429 (not processed), so a
        create that may have gone through is never sent twice."""
        path = httpx.URL(url).path
        for attempt in range(1, ATTEMPTS + 1):
            headers = {"Authorization": f"Bearer {self.access_token()[0]}", **(extra_headers or {})}
            t0 = time.perf_counter()
            try:
                r = self._client.request(method, url, headers=headers, **kwargs)
            except httpx.TransportError as e:
                log.warning("drive %s %s failed (%s), attempt %d", method, path, type(e).__name__, attempt)
                if not safe_to_retry or attempt == ATTEMPTS:
                    raise DriveWriteError(f"Drive didn't answer ({type(e).__name__}): try Save again") from e
            else:
                log.info("drive %s %s -> %d in %.2f s", method, path, r.status_code, time.perf_counter() - t0)
                retry = r.status_code == 429 or (safe_to_retry and r.status_code >= 500)
                if not retry or attempt == ATTEMPTS:
                    if r.status_code >= 400:
                        raise DriveWriteError(f"Drive answered {r.status_code} on {method} {path}", r.status_code)
                    return r
            time.sleep(2 ** (attempt - 1))
        raise AssertionError("unreachable")

    def folder(self, folder_id: str) -> dict:
        """A folder's id, name and whether this connection can add files to it."""
        params = {"fields": "id, name, mimeType, capabilities(canAddChildren)", "supportsAllDrives": "true"}
        return self._request("GET", f"{API}/files/{folder_id}", safe_to_retry=True, params=params).json()

    def child_names(self, parent: str) -> set[str]:
        """Names of the folders this app can see in `parent` (with drive.file: the ones it made)."""
        q = f"'{parent}' in parents and mimeType = '{FOLDER_MIME}' and trashed = false"
        params = {"q": q, "fields": "files(name)", "pageSize": 1000}
        body = self._request("GET", f"{API}/files", safe_to_retry=True, params=params).json()
        return {f["name"] for f in body.get("files", [])}

    def create_folder(self, name: str, parent: str) -> str:
        meta = {"name": name, "mimeType": FOLDER_MIME, "parents": [parent]}
        r = self._request("POST", f"{API}/files", safe_to_retry=False, params={"fields": "id"}, json=meta)
        return r.json()["id"]

    def upload(self, name: str, parent: str, data: bytes, mime: str = "image/jpeg") -> str:
        """A new file in `parent` (multipart upload). Never replaces a file of the same name."""
        boundary = f"mockup-{secrets.token_hex(16)}"  # never found inside the JPEG
        meta = json.dumps({"name": name, "parents": [parent]}).encode()
        body = (
            f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".encode()
            + meta
            + f"\r\n--{boundary}\r\nContent-Type: {mime}\r\n\r\n".encode()
            + data
            + f"\r\n--{boundary}--".encode()
        )
        r = self._request(
            "POST",
            UPLOAD,
            safe_to_retry=False,
            params={"uploadType": "multipart", "fields": "id"},
            content=body,
            extra_headers={"Content-Type": f"multipart/related; boundary={boundary}"},
        )
        return r.json()["id"]
