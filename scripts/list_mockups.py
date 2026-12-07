"""List the mockup library in Drive and check its shapes against the export sizes (HANDOVER §8).

make list-mockups            # MOCKUPS_FOLDER_ID from .env
uv run python -m scripts.list_mockups <folder-id>
"""

import statistics
import sys
from collections import Counter

from api.drive import DriveReader, load_service_account
from api.settings import get_settings
from engine.exports import EXPORTS, enlargement, largest_crop


def shape(w: int, h: int) -> str:
    r = w / h
    return "square" if 0.95 <= r <= 1.05 else ("landscape" if r > 1 else "portrait")


def main() -> int:
    settings = get_settings()
    folder_id = sys.argv[1] if len(sys.argv) > 1 else settings.mockups_folder_id
    if not folder_id:
        print("MOCKUPS_FOLDER_ID is not set (copy .env.example to .env).", file=sys.stderr)
        return 2

    drive = DriveReader(load_service_account(settings))
    files = drive.list_files(folder_id)
    images = [f for f in files if f["mimeType"].startswith("image/")]
    sized = [f for f in images if f.get("imageMediaMetadata", {}).get("width")]
    others = [f for f in files if not f["mimeType"].startswith("image/")]

    print(f"Folder {folder_id} as {drive.email}")
    print(f"{'file':52} {'size':>11} {'shape':9} {'Etsy keeps':>10} {'Etsy ×':>7} {'Shopify ×':>9}")
    etsy, shopify = EXPORTS
    for f in sized:
        w, h = f["imageMediaMetadata"]["width"], f["imageMediaMetadata"]["height"]
        cw, ch = largest_crop(w, h, etsy)
        keeps = cw * ch / (w * h)
        print(
            f"{f['path'][:52]:52} {f'{w}×{h}':>11} {shape(w, h):9} {keeps:>10.0%}"
            f" {enlargement(w, h, etsy):>7.2f} {enlargement(w, h, shopify):>9.2f}"
        )
    for f in images:
        if f not in sized:
            print(f"{f['path'][:52]:52} {'no size yet':>11}")

    print()
    print(f"Images: {len(images)} ({len(sized)} with size); other files: {len(others)}")
    if not sized:
        return 0
    dims = [(f["imageMediaMetadata"]["width"], f["imageMediaMetadata"]["height"]) for f in sized]
    shapes = Counter(shape(w, h) for w, h in dims)
    print("Shapes: " + ", ".join(f"{n} {s}" for s, n in shapes.most_common()))
    for spec in EXPORTS:
        ups = [enlargement(w, h, spec) for w, h in dims]
        need = sum(u > 1.0 for u in ups)
        print(
            f"{spec.platform.capitalize()} {spec.width}×{spec.height}: {need} of {len(ups)} need enlarging;"
            f" median ×{statistics.median(ups):.2f}, worst ×{max(ups):.2f}"
        )
    keeps = [largest_crop(w, h, etsy)[0] * largest_crop(w, h, etsy)[1] / (w * h) for w, h in dims]
    print(f"Etsy 4:3 crop keeps a median {statistics.median(keeps):.0%} of each image")
    return 0


if __name__ == "__main__":
    sys.exit(main())
