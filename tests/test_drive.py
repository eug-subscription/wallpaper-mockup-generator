"""Drive reader against a fake Drive: read-only scope, pagination, subfolders, retries."""

import httpx
import pytest

from api import drive
from api.drive import SCOPE, DriveReader

TOKEN_URI = "https://oauth2.googleapis.com/token"
FOLDER = "application/vnd.google-apps.folder"

# parent id -> pages of files
TREE = {
    "root": [
        [{"id": "a", "name": "b.png", "mimeType": "image/png"}, {"id": "sub", "name": "sub", "mimeType": FOLDER}],
        [{"id": "c", "name": "a.jpg", "mimeType": "image/jpeg"}],
    ],
    "sub": [[{"id": "d", "name": "c.png", "mimeType": "image/png"}]],
}


@pytest.fixture
def fake_drive(monkeypatch):
    claims, requests = {}, []
    monkeypatch.setattr(drive.crypt.RSASigner, "from_service_account_info", lambda info: object())
    monkeypatch.setattr(drive.jwt, "encode", lambda signer, c: claims.update(c) or b"signed")
    monkeypatch.setattr(drive.time, "sleep", lambda s: None)
    failures = {"left": 1}

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if str(request.url).startswith(TOKEN_URI):
            return httpx.Response(200, json={"access_token": "t0k", "expires_in": 3600})
        if failures["left"]:
            failures["left"] -= 1
            return httpx.Response(503)
        parent = request.url.params["q"].split("'")[1]
        page = int(request.url.params.get("pageToken", 0))
        body = {"files": TREE[parent][page]}
        if page + 1 < len(TREE[parent]):
            body["nextPageToken"] = str(page + 1)
        return httpx.Response(200, json=body)

    sa = {"client_email": "mockup-app@test.iam.gserviceaccount.com", "token_uri": TOKEN_URI}
    reader = DriveReader(sa, httpx.Client(transport=httpx.MockTransport(handler)))
    return reader, claims, requests


def test_lists_all_pages_and_subfolders(fake_drive):
    reader, _, _ = fake_drive
    paths = [f["path"] for f in reader.list_files("root")]
    assert paths == ["a.jpg", "b.png", "sub/c.png"]


def test_token_is_read_only_and_never_writes(fake_drive):
    reader, claims, requests = fake_drive
    reader.list_files("root")
    assert claims["scope"] == SCOPE == "https://www.googleapis.com/auth/drive.readonly"
    api_calls = [r for r in requests if not str(r.url).startswith(TOKEN_URI)]
    assert {r.method for r in api_calls} == {"GET"}
    assert all(r.headers["Authorization"] == "Bearer t0k" for r in api_calls)


def test_retries_server_errors(fake_drive):
    reader, _, requests = fake_drive
    reader.list_files("root")
    statuses = [r for r in requests if "files" in str(r.url)]
    assert len(statuses) == 4  # one 503, then root page 1, root page 2, sub
