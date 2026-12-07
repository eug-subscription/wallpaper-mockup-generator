"""Docker Compose reads `KEY=  # note` as the value "# note", so .env.example must keep comments on their own lines."""

import re
from pathlib import Path

ENV_EXAMPLE = Path(__file__).resolve().parents[1] / ".env.example"


def test_no_inline_comments():
    bad = [
        line for line in ENV_EXAMPLE.read_text().splitlines() if not line.startswith("#") and re.search(r"\s#", line)
    ]
    assert bad == []


def test_lists_every_setting_the_api_reads():
    from api.settings import Settings

    names = {line.split("=", 1)[0] for line in ENV_EXAMPLE.read_text().splitlines() if "=" in line and line[0] != "#"}
    assert {f.upper() for f in Settings.model_fields} <= names
