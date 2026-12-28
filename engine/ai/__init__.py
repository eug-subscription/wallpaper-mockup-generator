"""AI provider interface (HANDOVER §4.8). Nothing else in the codebase calls a model provider directly."""

from collections.abc import Callable
from pathlib import Path

from engine.ai.base import AIError, AIProvider, AIUnavailable
from engine.ai.kie import KieProvider

__all__ = ["AIError", "AIProvider", "AIUnavailable", "KieProvider", "make_provider"]


def make_provider(
    provider: str,
    *,
    kie_api_key: str = "",
    vision_model: str = "",
    image_model: str = "",
    cache_dir: Path | None = None,
    meter: Callable[[dict], None] | None = None,
    allow: Callable[[], None] | None = None,
    keep_edits: bool = True,
) -> AIProvider:
    """Build the provider named by AI_PROVIDER. AI_VISION_MODEL may list fallbacks, comma-separated. `meter`
    receives each paid call: provider, kind, model, credits, usd, ref (api/costs.py); `allow` is asked before each, and
    stops it by raising (api/limits.py). `keep_edits`: whether edited photos, tens of megabytes a room, go in the
    cache."""
    if provider == "kie":
        models = [m.strip() for m in vision_model.split(",") if m.strip()]
        options = {"cache_dir": cache_dir, "meter": meter, "allow": allow, "keep_edits": keep_edits}
        return KieProvider(kie_api_key, models, image_model, **options)
    if provider == "google":
        raise NotImplementedError("AI_PROVIDER=google is not set up yet: it needs its own API key (HANDOVER §4.8)")
    raise ValueError(f"unknown AI_PROVIDER: {provider!r}")
