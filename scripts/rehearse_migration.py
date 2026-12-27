"""Rehearse a database migration on a backup of the live database, before it goes live (WORKSPACES_PLAN.md, step 1): the
backup is restored into a throwaway Postgres of the same version, and

1. the version before answers for every page's data (its code, from git, on the restored database);
2. the migration runs, every record and link is compared, and the new version answers for the same pages: whatever
   differs is shown;
3. the way back runs and every record is compared again; then the migration once more.

    .venv/bin/python -m scripts.rehearse_migration ~/Downloads/<the backup> --before 9740d36

Only the database: no worker or cron runs on it, no file or Drive is touched, and no outside service is asked anything.
Prints counts and differences, never a record's contents. The container goes at the end; delete the backup yourself.
"""

import argparse
import gzip
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "0008"  # the live database's revision before
TOKEN = "rehearsal"
# asked of both versions, as the first ADMIN_EMAILS address; {m} and {p}: every mockup's and product's link
PAGES = (
    "/mockups",
    "/products",
    "/settings",
    "/costs?period=all",
    "/library/gaps",
    "/alerts?limit=200",
    "/drive",
    "/shopify",
)
ASK = """
import json, re, sys
from fastapi.testclient import TestClient
from api import queue
from api.main import app
queue.job_status = lambda job_id: None  # there's no queue here to ask about a mockup being prepared
c = TestClient(app, headers={"Authorization": "Bearer rehearsal", "X-User-Email": "rehearsal@example.com"})
me = c.get("/me")  # from step 2 a platform admin opens a workspace; before, they were in Funky's
if me.status_code == 200: c.headers["X-Workspace"] = me.json()["workspaces"][0]["tag"]
out = {}
def ask(path):
    r = c.get(path)
    assert r.status_code == 200, (path, r.status_code)
    out[path] = r.json()
    return out[path]
for path in PAGES: ask(path)
for m in out["/mockups"]["mockups"]: ask(f"/mockups/{m['id']}")
for p in out["/products"]["products"]:
    for r in ask(f"/products/{p['id']}")["renders"]:
        ask(f"/renders/{r['id']}/choices?all=true")
json.dump(out, open(sys.argv[1], "w"))
"""


def run(*command: str, **kw) -> str:
    done = subprocess.run(command, capture_output=True, text=True, **kw)
    if done.returncode:
        sys.exit(f"{' '.join(command[:4])} failed:\n{(done.stderr or done.stdout)[-3000:]}")
    return done.stdout


def dump_of(backup: Path, folder: Path) -> Path:
    """The database dump in a backup file: as it is, unzipped, or the one inside an archive."""
    head = backup.open("rb").read(300)
    if head[:4] == b"\x28\xb5\x2f\xfd":
        out = folder / "unpacked"
        run("zstd", "-q", "-d", str(backup), "-o", str(out))
        return dump_of(out, folder)
    if head[:2] == b"\x1f\x8b":
        out = folder / "unzipped"
        with gzip.open(backup) as src, out.open("wb") as dst:
            shutil.copyfileobj(src, dst)
        return dump_of(out, folder)
    if head[257:262] == b"ustar" and not head.startswith((b"toc.dat", b"PGDMP")):
        inside = folder / "archive"
        inside.mkdir()
        run("tar", "-xf", str(backup), "-C", str(inside), "--no-same-owner")
        found = [p for p in inside.rglob("*") if p.is_file() and not p.is_symlink() and p.stat().st_size]
        dumps = [p for p in found if p.suffix in (".sql", ".dump", ".gz", ".zst", ".backup", ".bak")] or found
        if len(dumps) != 1:
            sys.exit(f"which of these is the database? {[str(p.relative_to(inside)) for p in dumps][:20]}")
        return dump_of(dumps[0], folder)
    if b"PostgreSQL database cluster dump" in head:
        return one_database(backup, folder / "one.sql")
    return backup


def one_database(cluster: Path, out: Path) -> Path:
    """The app's database out of a dump of the whole server (pg_dumpall, as Elestio's backups are): what follows the
    `\\connect` to it. The server's accounts and their passwords are left out."""
    said, part, found = b"", [], []
    with cluster.open("rb") as f:
        for line in f:
            if line.startswith(b"-- Dumped from database version"):
                said = line
            elif line.startswith(b"\\connect "):  # never in the data, where a backslash is doubled
                part = [said]
            elif line.startswith(b"-- PostgreSQL database dump complete"):
                if any(x.startswith(b"CREATE TABLE public.alembic_version ") for x in part):
                    found.append(part)
                part = []
            elif part:
                part.append(line)
    if len(found) != 1:
        sys.exit(f"{len(found)} of the server's databases look like the app's, not one")
    out.write_bytes(b"".join(found[0]))
    return out


class Postgres:
    def __init__(self, version: str):
        self.name = f"rehearsal-{secrets.token_hex(4)}"
        volume = "/var/lib/postgresql" + ("" if int(version.split(".")[0]) >= 18 else "/data")
        env = ("-e", "POSTGRES_PASSWORD=rehearsal", "-e", "POSTGRES_DB=live")
        run(
            "docker",
            "run",
            "--rm",
            "-d",
            "--name",
            self.name,
            "-P",
            *env,
            "--tmpfs",
            volume,
            f"postgres:{version}-alpine",
        )
        for _ in range(60):
            if (
                subprocess.run(
                    ["docker", "exec", self.name, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"],
                    capture_output=True,
                ).returncode
                == 0
            ):
                break
            time.sleep(1)
        port = run("docker", "port", self.name, "5432").split()[0].rsplit(":", 1)[-1]
        self.url = f"postgresql://postgres:rehearsal@127.0.0.1:{port}/live"

    def restore(self, dump: Path) -> None:
        custom = dump.open("rb").read(8).startswith((b"PGDMP", b"toc.dat"))
        tool = ["pg_restore", "--no-owner", "--no-privileges", "-d", "live"] if custom else ["psql", "-q", "-d", "live"]
        with dump.open("rb") as f:
            done = subprocess.run(
                ["docker", "exec", "-i", self.name, *tool, "-U", "postgres"], stdin=f, capture_output=True, text=True
            )
        errors = [line for line in done.stderr.splitlines() if "ERROR" in line or "error:" in line]
        if errors:  # roles and extensions of Elestio's that aren't here; what matters is compared below
            print(f"  {len(errors)} notes while restoring, such as: {errors[0][:160]}")

    def stop(self) -> None:
        subprocess.run(["docker", "rm", "-f", self.name], capture_output=True)


def contents(url: str, columns: dict[str, list[str]] | None = None) -> tuple[dict, dict]:
    """Every table's rows, as a count and a fingerprint each, over the columns it has (or those given)."""
    from sqlalchemy import MetaData, create_engine, select

    from api.db import sqlalchemy_url

    engine = create_engine(sqlalchemy_url(url))
    meta = MetaData()
    meta.reflect(engine)
    columns = columns or {
        t.name: [c.name for c in t.columns] for t in meta.sorted_tables if t.name != "alembic_version"
    }
    out = {}
    with engine.connect() as db:
        for name, cols in columns.items():
            t = meta.tables[name]
            rows = sorted(repr(tuple(r)) for r in db.execute(select(*(t.c[c] for c in cols))))
            out[name] = (len(rows), hashlib.sha256("\n".join(rows).encode()).hexdigest()[:12])
    engine.dispose()
    return out, columns


def answers(code: Path, url: str, folder: Path) -> dict:
    """What the version in `code` answers for every page, on this database, with no outside service to ask."""
    out = folder / f"answers-{secrets.token_hex(3)}.json"
    off = dict.fromkeys(("KIE_API_KEY", "FAL_KEY", "GOOGLE_SA_JSON_B64", "AUTH_GOOGLE_ID", "AUTH_GOOGLE_SECRET"), "")
    env = {
        "PATH": os.environ["PATH"],
        "DATABASE_URL": url,
        "DATA_DIR": str(folder / "data"),
        "REDIS_URL": "redis://127.0.0.1:1/0",
    }
    env |= off | {"INTERNAL_API_TOKEN": TOKEN, "ADMIN_EMAILS": "rehearsal@example.com", "APP_ENCRYPTION_KEY": ""}
    run(sys.executable, "-c", f"PAGES = {PAGES!r}\n{ASK}", str(out), cwd=code, env=env | {"PYTHONPATH": str(code)})
    return json.loads(out.read_text())


def differences(a, b, at: str = "") -> list[str]:
    if isinstance(a, dict) and isinstance(b, dict):
        return [d for k in {**a, **b} for d in differences(a.get(k, "(none)"), b.get(k, "(none)"), f"{at}.{k}")]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [d for i, (x, y) in enumerate(zip(a, b, strict=True)) for d in differences(x, y, f"{at}[{i}]")]
    return [] if a == b else [at]


def alembic(url: str, *command: str) -> None:
    env = os.environ | {"DATABASE_URL": url}
    run(sys.executable, "-m", "alembic", "-c", "api/alembic.ini", *command, cwd=ROOT, env=env)


def check(what: str, ok: bool, detail: str = "") -> bool:
    print(f"  {'OK ' if ok else 'BAD'} {what}{f': {detail}' if detail else ''}")
    return ok


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("backup", type=Path)
    ap.add_argument("--before", required=True, help="the commit that's live now")
    ap.add_argument("--postgres", help="its version, when the backup doesn't say (18)")
    args = ap.parse_args()
    from sqlalchemy import create_engine, text

    from api.db import sqlalchemy_url
    from api.workspaces import bring_funkys_files

    fine, before_code = True, None
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        dump = dump_of(args.backup.expanduser(), folder)
        said = re.search(rb"Dumped from database version (\d+)", dump.open("rb").read(1 << 16))
        version = args.postgres or (said[1].decode() if said else "18")
        db = Postgres(version)
        try:
            print(f"Restoring into Postgres {version}")
            db.restore(dump)
            engine = create_engine(sqlalchemy_url(db.url))
            with engine.connect() as c:
                at = c.scalar(text("SELECT version_num FROM alembic_version"))
            if at != BASE:
                sys.exit(f"the backup is at revision {at}, not {BASE}")
            was, columns = contents(db.url)
            print("  " + ", ".join(f"{n} {t}" for t, (n, _) in was.items()))
            before_code = folder / "before"
            run("git", "worktree", "add", "--detach", str(before_code), args.before, cwd=ROOT)
            old = answers(before_code, db.url, folder)

            print("The migration")
            t0 = time.perf_counter()
            alembic(db.url, "upgrade", "head")
            fine &= check("it runs", True, f"{time.perf_counter() - t0:.1f} s")
            bring_funkys_files(folder / "data")  # as the container does next: its measuring guides, for one
            now, _ = contents(db.url, columns)
            # a connection replaced since is out of use, and goes: the newest is the one that worked
            replaced = {t for t in ("drive_connection", "shopify_connection") if was[t][0] > 1 and now[t][0] == 1}
            if replaced:
                print(f"      older connections, out of use, are removed: {', '.join(sorted(replaced))}")
            changed = [t for t in was if was[t] != now[t] and t not in replaced]
            fine &= check("every record is as it was", not changed, ", ".join(changed))
            with engine.connect() as c:
                ws = c.execute(text("SELECT * FROM workspaces")).mappings().one()
                fine &= check("one workspace, with a library folder", ws["id"] == 1 and bool(ws["library_folder_id"]))
                for kind in ("mockup", "product", "render"):
                    off = "count(*) FILTER (WHERE number <> id OR workspace_id <> 1)"
                    n, wrong, top = c.execute(text(f"SELECT count(*), {off}, max(id) FROM {kind}s")).one()
                    last = ws[f"last_{kind}"]
                    right = not wrong and last >= (top or 0)
                    fine &= check(f"{kind}s numbered as their links", right, f"{n}, the next is {last + 1}")
                servers = c.scalar(text("SELECT count(*) FROM alerts WHERE workspace_id IS NULL"))
                print(f"      {servers} of {was['alerts'][0]} alerts are no workspace's: low disk, the web app's own")
            new = answers(ROOT, db.url, folder)
            diff = [f"{p}{d}" for p in {**old, **new} for d in differences(old.get(p), new.get(p))]
            kinds = sorted({re.sub(r"\d+", "N", d) for d in diff})
            expected = {k for k in kinds if k.endswith(".tag") or k.startswith("/alerts") and k.endswith(".id")}
            fine &= check(
                f"{len(old)} pages answer the same", not set(kinds) - expected, "; ".join(set(kinds) - expected)[:600]
            )
            print(f"      new or renumbered, as planned: {', '.join(sorted(expected)) or 'nothing'}")

            print("The way back, and forward again")
            alembic(db.url, "downgrade", BASE)
            back, cols = contents(db.url)
            changed = [t for t in was if was[t] != back.get(t) and t not in replaced]
            fine &= check("every record and column is as it was", not changed and cols == columns, ", ".join(changed))
            fine &= check("the version before answers the same", answers(before_code, db.url, folder) == old)
            alembic(db.url, "upgrade", "head")
            fine &= check("the migration runs again", contents(db.url, columns)[0] == now)
            engine.dispose()
        finally:
            db.stop()
            if before_code:
                subprocess.run(
                    ["git", "worktree", "remove", "--force", str(before_code)], cwd=ROOT, capture_output=True
                )
    print("Passed. Now delete the backup." if fine else "NOT passed: don't deploy.")
    return 0 if fine else 1


if __name__ == "__main__":
    sys.exit(main())
