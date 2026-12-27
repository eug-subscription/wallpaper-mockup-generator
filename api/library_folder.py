"""Settings › Library: which folder of its own Google Drive a workspace's room photos come from (WORKSPACES_PLAN.md,
"Setting up a new workspace" 3–5, and "Changing the library folder later").

A folder is picked with the workspace's own Drive connection, which sees only what its Google account picked, so
another's folder typed in by its ID is refused. That connection doesn't see the photos inside: the app's robot (service)
account reads those, once the folder is shared with it. So a picked folder waits, unused, until Check reads it. The
first one then becomes the library. One that would replace a library waits for the shop to confirm, as the prepared
mockups whose photo isn't in it are deleted at the next sync, and preparing them again would cost again.
"""

import httpx
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from api.choose import FOLDERS, UNIVERSAL
from api.db import workspace_of
from api.drive import DriveReader, load_service_account
from api.drive_write import FOLDER_MIME, DriveWriteError
from api.library import PREPARED, is_photo, usable_from
from api.models import DriveConnection, Mockup, Workspace
from api.settings import get_settings

SUBFOLDERS = tuple(f.rstrip("/") for f in (*FOLDERS.values(), UNIVERSAL))
NOT_SHARED = "can't be read by the app yet: share it with {robot} as Viewer, then press Check again"


class LibraryFolderError(Exception):
    """A request that can't be done; the message is shown."""


def robot_email() -> str | None:
    """The address library folders are shared with; None when its key isn't on the server."""
    try:
        return load_service_account(get_settings())["client_email"]
    except OSError, ValueError, KeyError:
        return None


def _own(db: Session) -> Workspace:
    """As it is in the database now: a request that waited for Drive looks again."""
    return db.get(Workspace, workspace_of(db), populate_existing=True)


def view(db: Session) -> dict:
    ws = _own(db)

    def folder(fid: str | None, name: str | None) -> dict | None:
        return {"id": fid, "name": name} if fid else None

    return {
        "folder": folder(ws.library_folder_id, ws.library_folder_name),
        "new_folder": folder(ws.new_folder_id, ws.new_folder_name),
        "robot": robot_email(),
        "subfolders": list(SUBFOLDERS),
    }


def pick(db: Session, folder_id: str, writer) -> dict:
    """The folder picked in Google Picker, checked with the workspace's own connection (`writer`) and kept waiting. Only
    that it's a folder: it may be shared with the shop read-only. Returns it."""
    ws = _own(db)
    if folder_id == ws.library_folder_id:
        raise LibraryFolderError("that's the library folder already")
    conn = db.scalar(select(DriveConnection))
    if conn is not None and folder_id == conn.output_folder_id:
        raise LibraryFolderError("that's where finished products are saved: the library needs a folder of its own")
    try:
        info = writer.folder(folder_id)
    except DriveWriteError as e:
        if e.status in (403, 404):
            raise LibraryFolderError("this Drive connection can't see that folder: pick it with Pick folder") from e
        raise
    if info.get("mimeType") != FOLDER_MIME:
        raise LibraryFolderError("pick a folder")
    ws.new_folder_id, ws.new_folder_name = info["id"], info["name"][:400]
    db.flush()
    return {"id": info["id"], "name": info["name"]}


def cancel(db: Session) -> None:
    """Forget the picked folder: the library stays as it is."""
    ws = _own(db)
    ws.new_folder_id = ws.new_folder_name = None
    db.flush()


def _read(drive: DriveReader, folder_id: str, name: str | None) -> tuple[dict, list[dict]]:
    """The folder and the photos in it, as the robot account sees them."""
    called = f"“{name}”" if name else "The folder"
    try:
        info = drive.folder(folder_id)
        if info is None or info.get("trashed"):
            raise LibraryFolderError(f"{called} {NOT_SHARED.format(robot=drive.email)}")
        return info, [f for f in drive.list_files(folder_id) if is_photo(f)]
    except httpx.HTTPStatusError as e:
        if e.response.status_code in (403, 404):
            raise LibraryFolderError(f"{called} {NOT_SHARED.format(robot=drive.email)}") from e
        raise LibraryFolderError(f"Google Drive answered {e.response.status_code}: try again in a minute") from e
    except httpx.TransportError as e:
        raise LibraryFolderError("Google Drive didn't answer: try again in a minute") from e


def check(db: Session, drive: DriveReader) -> dict:
    """Read the picked folder, or with none waiting the library's: how many photos each subfolder has, how many are
    outside them and so never used, and how many mockups would go if it became the library. The first folder a
    workspace has becomes its library here (`switched`); a new one waits for `confirm`."""
    ws = _own(db)
    folder_id = ws.new_folder_id or ws.library_folder_id
    if not folder_id:
        raise LibraryFolderError("pick a folder first")
    waiting = ws.new_folder_id is not None
    name = ws.new_folder_name if waiting else ws.library_folder_name
    db.commit()  # nothing held in the database while Drive answers
    info, photos = _read(drive, folder_id, name)
    ws = _own(db)
    if (ws.new_folder_id or ws.library_folder_id) != folder_id:
        raise LibraryFolderError("another folder was picked meanwhile: press Check again")
    found = dict.fromkeys(SUBFOLDERS, 0)
    for f in photos:
        for sub in SUBFOLDERS:
            found[sub] += f["path"].lower().startswith(f"{sub.lower()}/")
    prepared = list(db.scalars(select(Mockup.drive_file_id).where(_was_prepared())))
    there = {f["id"] for f in photos}
    result = {
        "folder": {"id": folder_id, "name": info["name"]},
        "photos": found,
        "outside": sum(not usable_from(f["path"]) for f in photos),
        "prepared": len(prepared),
        "leaving": sum(fid not in there for fid in prepared) if waiting else 0,
        "switched": False,
        "waiting": waiting,
    }
    if not waiting:
        ws.library_folder_name = info["name"][:400]
    elif ws.library_folder_id is None and not result["leaving"]:
        _switch(ws, info["name"])
        result |= {"switched": True, "waiting": False}
    db.flush()
    return result


def confirm(db: Session, drive: DriveReader, folder_id: str, leaving: int) -> dict:
    """The library is the new folder from now on. It's read again first: with another folder picked since, or more
    mockups to go than the shop was told (`leaving`), nothing changes."""
    if _own(db).new_folder_id != folder_id:
        raise LibraryFolderError("another folder was picked since: press Check again")
    now = check(db, drive)
    if now["switched"]:
        return now
    if now["leaving"] > leaving:
        raise LibraryFolderError("the folder has changed since it was checked: press Check again")
    if not any(now["photos"].values()):  # a library no room could be picked from
        raise LibraryFolderError(f"there are no photos in its {' or '.join(f'“{s}”' for s in SUBFOLDERS)} yet")
    _switch(_own(db), now["folder"]["name"])
    db.flush()
    return now | {"switched": True, "waiting": False}


def _switch(ws: Workspace, name: str) -> None:
    ws.library_folder_id, ws.library_folder_name = ws.new_folder_id, name[:400]
    ws.new_folder_id = ws.new_folder_name = None


def _was_prepared():
    """The mockups that cost something to prepare, those being prepared again included."""
    return or_(Mockup.state.in_(PREPARED), Mockup.template_dir.is_not(None))
