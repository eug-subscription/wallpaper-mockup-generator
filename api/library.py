"""The mockup library: Drive sync, preparation into templates, and the admin's gate (HANDOVER §4.6, §5.4).

Used by the API (approve, exclude, fix, queue work) and the worker (sync and prepare jobs). Nothing here writes to
Drive: the service account only reads (CLAUDE.md non-negotiable 3).
"""

import hashlib
import logging
import os
import shutil
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from api import alt_tails, limits, queue
from api.choose import describe_room, find_subjects, kinds_of
from api.db import session, workspace_of
from api.design_files import read_design
from api.models import Mockup, now
from api.storage import PREVIEW_SIDE, PREVIEWS, THUMB_SIDE, mockup_dir, review_designs, scratch
from engine import qa
from engine.ai import AIError, AIUnavailable
from engine.imaging import decode, resize_long_side
from engine.prep.fix import SIZE_NOTES, Fix, validate
from engine.prep.pipeline import prepare_mockup, score
from engine.prep.record import Record, RecordedAI, RecordedSegmenter
from engine.prep.segment import SegmentError
from engine.render import checker_preview, render
from engine.template import TEMPLATE_VERSION

log = logging.getLogger(__name__)

PREPARED = ("ready", "needs_fix", "excluded")  # states with a finished preparation
# what queuing a preparation overwrites on its mockup. Its job carries them, so that one stopped before it changed
# anything puts the mockup back exactly (put_back)
OVERWRITTEN = (
    *("state", "error", "approved_by", "approved_at", "excluded_by", "excluded_at", "exclude_reason"),
    *("fix_json", "fixed_by", "fixed_at"),
)


@dataclass
class SyncResult:
    listed: int = 0
    new: int = 0
    changed: int = 0
    renamed: int = 0
    removed: int = 0
    restored: int = 0
    outside: int = 0  # photos in none of the subfolders rooms are picked from
    to_prepare: dict[int, int] = field(default_factory=dict)  # each one's number, by its internal id
    removed_ids: list[int] = field(default_factory=list)  # their files go too (worker.jobs.sync_drive)

    def counts(self) -> dict:
        lists = ("to_prepare", "removed_ids")
        return {k: v for k, v in self.__dict__.items() if k not in lists} | {"to_prepare": len(self.to_prepare)}


def is_photo(f: dict) -> bool:
    return f.get("mimeType", "").startswith("image/")


def usable_from(path: str) -> bool:
    """Whether a photo is in a folder rooms are picked from ("For murals", "For patterns", "Universal")."""
    return bool(kinds_of(path))


def sync_listing(db: Session, files: list[dict], auto_prepare: bool) -> SyncResult:
    """Bring the workspace's mockups in line with a listing of its library folder (DriveReader.list_files). Returns
    what to prepare:
    new files when auto_prepare is on; changed files and templates of an older version when they'd been prepared.
    Mockups whose photo is gone from Drive are deleted (owner, 8 Dec 2026), except while one is preparing (next
    sync), and never on an empty listing (the folder unshared by mistake).

    A photo outside the subfolders rooms are picked from isn't taken in, and one not prepared yet goes when it's moved
    out of them: preparing it would cost money, and it would never be picked. A prepared one stays, as it can be moved
    back (WORKSPACES_PLAN.md, step 2)."""
    r = SyncResult()
    images = [f for f in files if is_photo(f)]
    r.listed = len(images)
    r.outside = sum(not usable_from(f["path"]) for f in images)
    known = {m.drive_file_id: m for m in db.scalars(select(Mockup))}
    seen = set()
    for f in images:
        meta = f.get("imageMediaMetadata") or {}
        m = known.get(f["id"])
        usable = usable_from(f["path"])
        if not usable and (m is None or (m.state == "new" and m.template_dir is None)):
            continue
        seen.add(f["id"])
        if m is None:
            m = Mockup(
                drive_file_id=f["id"],
                drive_md5=f.get("md5Checksum", ""),
                name=f["path"],
                width=meta.get("width"),
                height=meta.get("height"),
                state="new",
                issues_json=[],
                descriptor_json={},
                metrics_json={},
            )
            db.add(m)
            r.new += 1
            continue
        if not m.in_drive:
            m.in_drive = True
            r.restored += 1
        if m.name != f["path"]:
            m.name = f["path"]
            r.renamed += 1
        if m.drive_md5 != f.get("md5Checksum", "") and f.get("md5Checksum"):
            # a new photo under the same file: its old fix, approval and template no longer apply
            m.drive_md5 = f["md5Checksum"]
            m.width, m.height = meta.get("width"), meta.get("height")
            was_prepared = m.state in PREPARED or m.template_dir is not None
            m.state, m.stopped = "new", None
            m.fix_json = m.fixed_by = m.fixed_at = None
            m.approved_by = m.approved_at = None
            r.changed += 1
            if was_prepared and usable:
                db.flush()
                r.to_prepare[m.id] = m.number
    if images:
        for m in known.values():
            if m.drive_file_id not in seen and m.state != "preparing":
                r.removed_ids.append(m.id)
                db.delete(m)
        r.removed = len(r.removed_ids)
    db.flush()
    todo = select(Mockup.id, Mockup.number).where(Mockup.in_drive)
    if auto_prepare:
        new = db.execute(select(Mockup.id, Mockup.number, Mockup.name).where(Mockup.in_drive, Mockup.state == "new"))
        r.to_prepare |= {i: n for i, n, name in new if usable_from(name)}
    older = todo.where(Mockup.state.in_(PREPARED), Mockup.template_version < TEMPLATE_VERSION)
    r.to_prepare |= {i: n for i, n in db.execute(older)}
    r.to_prepare = dict(sorted(r.to_prepare.items()))
    return r


def as_it_is(m: Mockup) -> dict:
    """What queuing its preparation overwrites. Taken before anything of it is changed, a new fix included."""
    return {k: getattr(m, k) for k in OVERWRITTEN}


def replays(m: Mockup) -> bool:
    """Whether preparing it again only replays its saved AI answers, which is free: it has a finished preparation. One
    whose photo is new or changed, or whose last preparation failed, needs new ones."""
    return m.state in PREPARED and m.template_dir is not None


def queue_up(
    db: Session,
    mockups: list[Mockup],
    *,
    by_hand: bool,
    was: dict | None = None,
    paid: bool | None = None,
    new_plate: bool = False,
) -> list[Mockup]:
    """Queue the preparation of these mockups, but for those with a job waiting or running already; returns those
    queued. Asked for `by_hand`, their earlier exclusion and approval no longer stand; a Drive check's leave them.
    `was`: how a single one was, when the caller has changed it since (as_it_is). `paid`: whether they need new AI
    answers, when their state doesn't tell (replays).

    Committed before the jobs are queued: one that's stopped as it starts puts its mockup back at once, which this would
    then have overwritten."""
    todo = [m for m in mockups if not queue.is_preparing(m.id)]
    jobs = []
    for m in todo:
        jobs.append((m.id, m.number, was or as_it_is(m), not replays(m) if paid is None else paid))
        m.state, m.error, m.stopped = "preparing", None, None
        if by_hand:
            m.excluded_by = m.excluded_at = m.exclude_reason = None
            m.approved_by = m.approved_at = None
    ws = workspace_of(db)
    db.commit()
    for mid, number, before, needs in jobs:
        queue.enqueue_prepare(ws, mid, number, before, paid=needs, new_plate=new_plate)
    return todo


def put_back(ws: int, mockup_id: int, was: dict, why: str) -> None:
    """A preparation stopped by the spending cap or a pause before it changed anything: its mockup is as it was before
    it was queued, and says why (api/limits.py). One alert for the whole batch."""
    with session(ws) as db:
        m = db.get(Mockup, mockup_id)
        if m is None or m.state != "preparing":
            return
        for k in OVERWRITTEN:
            setattr(m, k, was[k])
        m.stopped = why
        limits.tell_rooms(db, why)


def reap_stale(db: Session, status_of: Callable[[int], str | None]) -> int:
    """Mockups left in 'preparing' whose job is gone or failed (a worker restart, or out of memory) -> failed."""
    n = 0
    for m in db.scalars(select(Mockup).where(Mockup.state == "preparing")):
        if status_of(m.id) in (None, "failed", "stopped", "canceled"):
            m.state = "failed"
            m.error = "Preparation stopped unexpectedly (the worker restarted or ran out of memory). Prepare again."
            n += 1
    return n


def _md5(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_original(drive, directory: Path, file_id: str, md5: str, name: str) -> Path:
    """The Drive file in the mockup's folder, downloaded only when missing or changed (checked by md5)."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"original{Path(name).suffix.lower() or '.img'}"
    if path.is_file() and (not md5 or _md5(path) == md5):
        return path
    data = drive.download(file_id)
    if md5 and hashlib.md5(data).hexdigest() != md5:
        raise ValueError("the downloaded file doesn't match Drive's checksum")
    for old in directory.glob("original.*"):
        if old != path:
            old.unlink()
    tmp = path.with_name(f".{path.name}.{os.getpid()}")  # the thumbnail job and a preparation may fetch it at once
    tmp.write_bytes(data)
    os.replace(tmp, path)
    return path


def _jpg(path: Path, img: np.ndarray, side: int, quality: int = 88) -> None:
    cv2.imwrite(str(path), resize_long_side(img, side), [cv2.IMWRITE_JPEG_QUALITY, quality])


# Grid-size copies of previews, made on first request: the cleaned room for Swap's strip of candidates, and the
# review renders for the library's cards (the room on real wallpaper, owner, 10 Dec 2026).
LAZY_THUMBS = {
    "thumb_plate.jpg": "preview_plate.jpg",
    "thumb_pattern.jpg": "preview_pattern.jpg",
    "thumb_mural.jpg": "preview_mural.jpg",
}


def lazy_thumb(directory: Path, name: str) -> None:
    """Make `name` (a LAZY_THUMBS key) from its preview if it's missing. A re-preparation removes it with the other
    previews, so it's made again from the new ones."""
    path = directory / name
    img = None if path.is_file() else cv2.imread(str(directory / LAZY_THUMBS[name]), cv2.IMREAD_COLOR)
    if img is not None:
        tmp = scratch(path)
        _jpg(tmp, img, THUMB_SIDE, 82)
        os.replace(tmp, path)


def _review_renders(tmp: Path, p, designs: dict[str, list[Path]], mockup_id: int) -> list[dict]:
    """One pattern and one mural on the wall, from the review designs in turn, with their render QA (RENDER_ENGINE §5),
    so the admin judges real wallpaper before approving."""
    out = []
    for kind, paths in designs.items():
        if not paths:
            continue
        path = paths[mockup_id % len(paths)]
        r = render(p.plate, p.template, read_design(path.read_bytes()), kind)
        result = qa.check(p.plate, p.template, r, kind)
        _jpg(tmp / f"preview_{kind}.jpg", r.image, PREVIEW_SIDE)
        cv2.imwrite(str(tmp / f"render_{kind}.jpg"), r.image, [cv2.IMWRITE_JPEG_QUALITY, 90])
        out.append({"kind": kind, "design": path.name, "qa_ok": bool(result["ok"]), "qa": result.get("reasons", [])})
        del r
    return out


def _write_outputs(tmp: Path, original: np.ndarray, p, designs: dict[str, list[Path]], mockup_id: int) -> list:
    """Template, plate and previews into a temporary folder: they go in once everything's done (_move_in), so a run that
    fails or is stopped leaves the old ones. Returns the review renders' QA."""
    review: list[dict] = []
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    _jpg(tmp / "preview_original.jpg", original, PREVIEW_SIDE)
    if p.template is not None:
        p.template.save(tmp)
        cv2.imwrite(str(tmp / "plate.png"), p.plate, [cv2.IMWRITE_PNG_COMPRESSION, 3])
        _jpg(tmp / "preview_plate.jpg", p.plate, PREVIEW_SIDE)
        checker = checker_preview(p.plate, p.template)
        _jpg(tmp / "preview_checker.jpg", checker, PREVIEW_SIDE)
        _jpg(tmp / "thumb.jpg", checker, THUMB_SIDE, 82)
        alpha = np.round(p.template.alpha * 255).astype(np.uint8)
        cv2.imwrite(str(tmp / "preview_mask.png"), resize_long_side(alpha, PREVIEW_SIDE))
        review = _review_renders(tmp, p, designs, mockup_id)
    else:  # not a room, or no wall: only the photo to show
        _jpg(tmp / "thumb.jpg", original, THUMB_SIDE, 82)
    return review


def _move_in(tmp: Path, directory: Path) -> None:
    for stale in ("plate.png", "template.npz", "meta.json", *PREVIEWS):
        if stale != "thumb_original.jpg" and not (tmp / stale).exists():
            (directory / stale).unlink(missing_ok=True)
    for f in tmp.iterdir():
        os.replace(f, directory / f.name)
    tmp.rmdir()


def size_only(m: Mockup) -> bool:
    """Whether an estimated size is all that keeps a mockup from Ready, so a look at the renders settles it. A wall
    taller than its ceiling isn't an estimate but a wrong size, so that still needs a fix."""
    rest = [i for i in m.issues_json or [] if i not in SIZE_NOTES]
    return m.state == "needs_fix" and "wall_too_tall" not in rest and score(rest)[1] == "ready"


def room_check(m: Mockup) -> bool:
    """Whether the plate check alone says the AI changed the room, which a look at both pictures settles. Not for a
    room with no AI copy at all (every reply reframed): its wall may still have the old wallpaper. Nor for one the admin
    excluded."""
    changed = "plate_changed_room" in (m.issues_json or []) and m.plate_kind in ("clean", "upscaled")
    return changed and m.state in ("needs_fix", "excluded") and m.excluded_by is None


def accept(m: Mockup, issues: set[str]) -> None:
    """The admin has judged these issues fine on the pictures: they're accepted, for later preparations too, and the
    mockup is scored without them. Nothing is prepared again, as nothing in the picture changes."""
    notes = sorted(set(m.issues_json) & issues)
    fix = dict(m.fix_json or {})
    m.fix_json = validate(fix | {"accept": [*(fix.get("accept") or []), *notes]})
    m.issues_json = [i for i in m.issues_json if i not in issues]
    metrics = dict(m.metrics_json or {})
    m.metrics_json = metrics | {"issues_cleared": sorted({*(metrics.get("issues_cleared") or []), *notes})}
    m.confidence, m.state = score(m.issues_json)


def make_thumbnail(ws: int, mockup_id: int, *, drive, data_dir: Path) -> bool:
    """The Drive photo as a grid thumbnail and a preview, before any preparation (free: a Drive download).
    The original is kept, so preparing it later needn't download it again."""
    with session(ws) as db:
        m = db.get(Mockup, mockup_id)
        if m is None or not m.in_drive:
            return False
        file_id, md5, name = m.drive_file_id, m.drive_md5, m.name
    directory = mockup_dir(data_dir, mockup_id)
    if (directory / "thumb_original.jpg").is_file():
        return False
    original = decode(fetch_original(drive, directory, file_id, md5, name).read_bytes())
    if not (directory / "preview_original.jpg").is_file():
        _jpg(directory / "preview_original.jpg", original, PREVIEW_SIDE)
    _jpg(directory / "thumb_original.jpg", original, THUMB_SIDE, 82)
    with session(ws) as db:
        m = db.get(Mockup, mockup_id)
        if m.width is None:
            m.width, m.height = original.shape[1], original.shape[0]
    return True


def _describe_room(descriptor: dict, ai, sam, new: Path, record: Path, copy_ai: Callable | None) -> None:
    """The room descriptor for choosing the 10 (api/choose.py), from the plate in `new`, the boxes of its people and
    pets for the crops, and then what its Shopify squares show, for their alt texts (api/alt_tails.py; `copy_ai` makes
    the provider for those). If a model fails, that part is done when the mockup is first chosen from, or at Save."""
    mockup = record.parent.name
    try:
        if room := describe_room(ai, new, record):
            descriptor["room"] = room
    except AIError:
        log.exception("room description failed for %s", mockup)
        return
    if room and sam is not None:
        try:
            descriptor["subjects"] = find_subjects(sam, new, room, record)
        except SegmentError:
            log.exception("finding people and pets failed for %s", mockup)
    if room and copy_ai is not None:
        try:
            descriptor["shopify_crops"] = alt_tails.describe_room(copy_ai(), new, descriptor, record)
        except (AIError, *alt_tails.UNREADABLE):
            log.exception("describing the Shopify squares failed for %s", mockup)


def prepare_one(
    ws: int,
    mockup_id: int,
    *,
    drive,
    sam,
    ai,
    data_dir: Path,
    new_plate: bool = False,
    will_retry: bool = False,
    copy_ai: Callable | None = None,
) -> str:
    """Prepare one mockup into its template (RENDER_ENGINE §3), replaying the admin's fix. Returns the new state.
    `new_plate`: forget the recorded plate and have the image model clean the photo again (a paid call).
    `will_retry`: the caller tries again later if the AI service is down, so the mockup stays "preparing" then.
    `copy_ai`: makes the provider that writes the alt-text endings (_describe_room); without it, none are written.
    Stopped at a paid call by the providers' gate (limits.Stopped), it leaves the mockup's files as they were, and the
    caller puts the rest back."""
    t0 = time.perf_counter()
    with session(ws) as db:
        m = db.get(Mockup, mockup_id)
        if m is None:
            raise LookupError("the mockup has left the library")
        m.state, m.error, m.stopped = "preparing", None, None
        file_id, md5, name, fix = m.drive_file_id, m.drive_md5, m.name, Fix.from_json(m.fix_json)
    directory = mockup_dir(data_dir, mockup_id)
    new = directory / ".new"
    try:
        original = decode(fetch_original(drive, directory, file_id, md5, name).read_bytes())
        # replay this mockup's own AI and SAM answers, so a fix or a re-run changes only what it should
        record = Record(directory / "record")
        if new_plate:
            record.new_plate()
        recorded_ai = RecordedAI(ai, record) if ai is not None else None
        p = prepare_mockup(
            original,
            RecordedSegmenter(sam, record),
            ai=recorded_ai,
            upscale=True,
            fix=fix,
            first_plate=record.first_plate(),
        )
        review = _write_outputs(new, original, p, review_designs(data_dir, ws), mockup_id)
        if p.template is not None and ai is not None:
            _describe_room(p.descriptor, ai, sam, new, record.directory, copy_ai)
        _move_in(new, directory)
    except limits.Stopped:
        shutil.rmtree(new, ignore_errors=True)
        raise
    except Exception as e:
        down = isinstance(e, AIUnavailable)
        if down and will_retry:
            raise
        log.exception("prepare failed for mockup %s", mockup_id)
        with session(ws) as db:
            m = db.get(Mockup, mockup_id)
            m.state = "failed"
            m.error = f"{e}. Prepare again later." if down else f"{type(e).__name__}: {e}"[:2000]
        raise
    with session(ws) as db:
        m = db.get(Mockup, mockup_id)
        m.state = "excluded" if m.excluded_by else p.state  # the admin's exclusion stands
        if m.state != "ready":
            m.approved_by = m.approved_at = None
        m.confidence, m.issues_json = p.confidence, p.issues
        m.descriptor_json, m.metrics_json = p.descriptor, p.metrics | {"review": review}
        m.plate_kind = p.template.plate_kind if p.template is not None else "original"
        m.template_dir = str(directory.relative_to(data_dir))
        m.thumb_path = str((directory / "thumb.jpg").relative_to(data_dir))
        m.template_version = TEMPLATE_VERSION
        m.width, m.height = original.shape[1], original.shape[0]
        m.prepared_at = now()
        state = m.state
    log.info(
        "prepared mockup %s: %s in %.1f s (record: %d replayed, %d asked)",
        mockup_id,
        state,
        time.perf_counter() - t0,
        record.hits,
        record.misses,
    )
    return state
