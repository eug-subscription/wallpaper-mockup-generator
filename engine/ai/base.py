"""The AI provider interface (HANDOVER §4.8). Every vision- and image-model call goes through it.

Rules (CLAUDE.md non-negotiable 1): `edit_image` only ever receives room photos, never a design file.
`describe` may receive a design, downscaled to at most 1024 px on the long side, for description only.
`rate` and `generate_image` arrive with Phase 3, where they are used.
"""

from typing import Protocol

import numpy as np


class AIError(RuntimeError):
    """A provider call failed after its retries."""


class AIProvider(Protocol):
    def describe(self, image: np.ndarray, prompt: str, schema: dict) -> dict:
        """Answer `prompt` about a BGR image as JSON matching `schema`."""
        ...

    def edit_image(self, image: np.ndarray, instruction: str, size: str = "4K", variant: int = 0) -> np.ndarray:
        """Edit a BGR room photo; returns the edited BGR image (size 1K, 2K or 4K on the long side).

        `variant` only distinguishes repeat attempts in the cache, so a rejected result can be asked for again.
        """
        ...
