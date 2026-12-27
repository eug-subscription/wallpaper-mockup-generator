"""The local app (`make dev`), as the review scripts read it: its API, and where its rooms' files are."""

import json
import subprocess
import sys
import urllib.request
from functools import lru_cache
from pathlib import Path

from api.models import FUNKY
from api.settings import get_settings
from api.workspaces import admin_emails

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
REVIEW_DESIGNS = DATA / "workspaces" / str(FUNKY) / "review_designs"
API = "http://127.0.0.1:8000"


@lru_cache
def funkys_tag() -> str:
    """Funky's workspace, the oldest, as the API knows it: the review scripts work on its rooms and designs."""
    return _ask("/me", {})["workspaces"][0]["tag"]


def api(path: str, body: dict | None = None, timeout: float = 10) -> dict:
    """An API answer in Funky's workspace, asked for as the first ADMIN_EMAILS address."""
    return _ask(path, {"X-Workspace": funkys_tag(), "X-Tab": funkys_tag()}, body, timeout)


def _ask(path: str, headers: dict[str, str], body: dict | None = None, timeout: float = 10) -> dict:
    if not admin_emails():  # the API refuses a call without one
        sys.exit("ADMIN_EMAILS is empty in .env: put any address there, then run `make dev` again")
    token = get_settings().internal_api_token.get_secret_value()
    headers = headers | {"Authorization": f"Bearer {token}", "X-User-Email": admin_emails()[0]}
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(API + path, data=data, headers=headers | {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


@lru_cache
def _folders() -> dict[str, int]:
    compose = ["docker", "compose", "-f", "docker-compose.yml", "-f", "docker-compose.local.yml"]
    command = [*compose, "exec", "-T", "api", "python", "-m", "api.workspaces", "rooms"]
    return json.loads(subprocess.run(command, cwd=ROOT, check=True, capture_output=True, text=True).stdout)


def room_dir(number: int) -> Path:
    """A mockup's files. Its folder is its internal id, which the API never says, so the api container is asked."""
    return DATA / "mockups" / str(_folders()[str(number)])
