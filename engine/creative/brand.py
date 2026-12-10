"""Brand registry: the only path from brand configuration to renderers.

Renderers call `load_brand` and receive validated BrandTokens; they never
import brand internals directly, so adding a brand or version requires no
renderer changes.
"""

from __future__ import annotations

import json
from functools import lru_cache
from importlib import import_module

from engine.creative.tokens import BrandTokens

_REGISTRY: dict[tuple[str, str], str] = {
    ("loop_lore", "1"): "engine.creative.brands.loop_lore.v1.theme:LOOP_LORE_V1",
}


@lru_cache(maxsize=None)
def load_brand(brand: str, version: str = "1") -> BrandTokens:
    """Return validated tokens for a registered brand version."""
    try:
        target = _REGISTRY[(brand, version)]
    except KeyError:
        available = sorted(f"{b}@{v}" for b, v in _REGISTRY)
        raise KeyError(
            f"Unknown brand version {brand}@{version}; available: {available}"
        ) from None
    module_name, _, attribute = target.partition(":")
    tokens = getattr(import_module(module_name), attribute)
    return BrandTokens.model_validate(tokens.model_dump())


def brand_tokens_json(tokens: BrandTokens) -> str:
    """Serialize tokens for renderer consumption (Remotion reads this file)."""
    return json.dumps(tokens.model_dump(), indent=2, ensure_ascii=False) + "\n"
