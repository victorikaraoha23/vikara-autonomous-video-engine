"""Render profiles: trade intermediate quality for render speed.

Delivery encoding is unaffected: every profile still produces the normalised,
universally compatible H.264 master. Profiles only change how Remotion renders
the intermediate scene clips (CRF, resolution scale, JPEG frame quality).
"""

from __future__ import annotations

RENDER_PROFILES: dict[str, dict[str, str]] = {
    "fast_preview": {"crf": "26", "scale": "0.5", "jpeg_quality": "60"},
    "standard": {"crf": "16", "scale": "1", "jpeg_quality": "80"},
    "high": {"crf": "12", "scale": "1", "jpeg_quality": "95"},
}

DEFAULT_PROFILE = "standard"


def profile_settings(profile: str) -> dict[str, str]:
    try:
        return RENDER_PROFILES[profile]
    except KeyError:
        raise ValueError(
            f"Unknown render profile {profile!r}; expected one of {sorted(RENDER_PROFILES)}"
        ) from None


def normalise_profile(value: object, default: str = DEFAULT_PROFILE) -> str:
    """Accept request-level profile hints; unknown values fall back to default."""
    if isinstance(value, str) and value in RENDER_PROFILES:
        return value
    return default
