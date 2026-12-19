"""The AI provider interface (HANDOVER §4.8). Every vision- and image-model call goes through it.

Rules (CLAUDE.md non-negotiable 1): `edit_image` only ever receives room photos, never a design file.
`describe` may receive a design, downscaled to at most 1024 px on the long side, for description only.
`ask` is text only: rating rooms against a design's description (engine/choose.py). `generate_image` (gap-filling
rooms, §6.5) arrives when it's used.
`reasoning_effort` ("low") asks the chat model to think less; without it, it thinks as much as the provider has it do.
"""

from typing import Protocol

import numpy as np

UNAVAILABLE = "The AI service is temporarily unavailable"  # shown to ops as it is


class AIError(RuntimeError):
    """A provider call failed after its retries."""


class AIUnavailable(AIError):
    """It failed on the provider's side (overloaded, paused, down): the same call may work in a few minutes."""


class AIProvider(Protocol):
    def describe(self, image: np.ndarray, prompt: str, schema: dict, reasoning_effort: str | None = None) -> dict:
        """Answer `prompt` about a BGR image as JSON matching `schema`."""
        ...

    def ask(self, prompt: str, schema: dict, reasoning_effort: str | None = None) -> dict:
        """Answer a text-only `prompt` as JSON matching `schema`."""
        ...

    def edit_image(self, image: np.ndarray, instruction: str, size: str = "4K", variant: int = 0) -> np.ndarray:
        """Edit a BGR room photo; returns the edited BGR image (size 1K, 2K or 4K on the long side).

        `variant` only distinguishes repeat attempts in the cache, so a rejected result can be asked for again.
        """
        ...
