"""Render engine: prepare a room photo once (template), then place designs on it.

Ported from reference/wall_mockup_demo.py (Nov 2026) with unchanged behaviour; units are inches.
See docs/RENDER_ENGINE.md.
"""

from engine.prep import prepare
from engine.render import render
from engine.template import Template

__all__ = ["Template", "prepare", "render"]
