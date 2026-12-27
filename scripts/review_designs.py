"""Fetch the designs the library previews with: the test set's Patterns and Murals (HANDOVER §11 A8) into Funky's
workspace, DATA_DIR/workspaces/1/review_designs/{pattern,mural}/ (RENDER_ENGINE §2). Every preparation renders one of
each on the mockup, so the admin judges real wallpaper, not only the checkerboard, before approving.

    uv run python -m scripts.review_designs [target-dir]     # default: ./data/workspaces/1/review_designs

On the server, copy the folder into the pipeline's data/ (the server has no TESTSET_FOLDER_ID).
"""

import sys
from pathlib import Path

from api.drive import DriveReader, load_service_account
from api.models import FUNKY
from api.settings import get_settings
from api.storage import workspace_dir


def main() -> int:
    s = get_settings()
    if not s.testset_folder_id:
        print("TESTSET_FOLDER_ID is not set in .env", file=sys.stderr)
        return 2
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else workspace_dir(Path("data"), FUNKY) / "review_designs"
    drive = DriveReader(load_service_account(s))
    n = 0
    for f in drive.list_files(s.testset_folder_id):
        folder = f["path"].split("/")[0]
        if folder not in ("Patterns", "Murals") or not f["mimeType"].startswith("image/"):
            continue
        kind = "pattern" if folder == "Patterns" else "mural"
        path = target / kind / f["path"].split("/")[-1]
        if not path.is_file():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(drive.download(f["id"]))
        n += 1
        print(f"{kind:8} {path.name}")
    print(f"{n} designs in {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
