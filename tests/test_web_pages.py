"""What the web app's own code must keep to for the workspaces' sake (WORKSPACES_PLAN.md, step 2), read from its source:
it has no tests of its own beyond the type check and lint."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_nothing_of_funkys_is_on_the_screens():
    """The web app's own words name no shop, nor our docs (WORKSPACES_PLAN.md, "Funky's names out of the code")."""
    named = re.compile(r"funky|lotus wallpapers|ae2fac|auto-generated designs|handover", re.I)
    comment = re.compile(r"^\s*(//|\*|/\*|\{/\*).*$|\s//\s.*$", re.M)
    found = {}
    for path in [*(ROOT / "web" / "app").rglob("*.ts*"), *(ROOT / "web" / "lib").rglob("*.ts*")]:
        if hits := named.findall(comment.sub("", path.read_text())):
            found[path.name] = hits
    assert not found


def test_every_page_knows_its_workspace():
    """Each page that shows a workspace's data is wrapped in it, so a tab left open never turns into another's."""
    outside = {"app/page.tsx", "app/signin/page.tsx"}
    outside |= {f"app/admin/{p}page.tsx" for p in ("", "costs/", "errors/", "server/")}  # the platform admin's
    web = ROOT / "web"
    pages = {str(p.relative_to(web)): p.read_text() for p in (web / "app").rglob("page.tsx")}
    assert outside <= set(pages)
    # whatever the part that reads the data returns: an early return outside it was missed (review, 27 Dec 2026)
    shown = {
        name: re.findall(r"\breturn\s*\(?\s*<(\w+)", source.partition("\nasync function ")[2])
        for name, source in pages.items()
        if name not in outside
    }
    assert not {name: tags for name, tags in shown.items() if set(tags) != {"InWorkspace"}}
