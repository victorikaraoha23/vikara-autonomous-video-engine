"""Render the Loop Lore reference showcase with full QA artifacts.

Usage:
    python scripts/render_showcase.py [--profile standard] [--base data/showcase] [--only overthinking]

Produces, per topic: final.mp4, thumbnail, manifest, sampled frames,
contact sheet, technical report, and a creative report documenting that the
AI review was skipped when no provider is configured. MP4s and QA artifacts
are not committed; run this script to regenerate them.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

# Free neural narration by default; override with VIKARA_NARRATION_PROVIDER.
os.environ.setdefault("VIKARA_NARRATION_PROVIDER", "edge")

from engine.animation.timeline import build_timeline
from engine.audio.production import plan_job_audio
from engine.qa.contact_sheet import build_contact_sheet
from engine.qa.creative import sample_frames
from engine.qa.technical import run_technical_qa
from engine.rendering.pipeline import render_video_spec
from engine.rendering.profiles import normalise_profile
from engine.showcase.loop_lore import SHOWCASE_NARRATION, SHOWCASE_SPECS


def render_one(name: str, spec, base_dir: Path, profile: str, tone: str) -> dict:
    output_dir = base_dir / name
    narration_script = SHOWCASE_NARRATION.get(name)
    audio = plan_job_audio(
        spec,
        narration_script,
        job_id=f"showcase-{name}",
        job_dir=output_dir,
        include_music=True,
        include_captions=True,
        tone=tone,
    )
    mix_path = audio["mix"]["file"] if audio.get("mix") else None
    result = render_video_spec(
        spec, output_dir, audio_path=mix_path, render_profile=profile
    )
    qa_dir = output_dir / "qa"
    qa_dir.mkdir(parents=True, exist_ok=True)

    technical = run_technical_qa(
        spec,
        output_dir,
        audio_manifest=audio,
        include_captions=bool(audio.get("captions")),
        require_audio=True,
    )
    (qa_dir / "technical_report.json").write_text(
        json.dumps(technical, indent=2), encoding="utf-8"
    )

    frames = sample_frames(
        build_timeline(spec), Path(result["output_file"]), output_dir, max_frames=12
    )
    contact_sheet = None
    if frames:
        contact_sheet = build_contact_sheet(frames, qa_dir / "contact_sheet.jpg")

    creative_report = {
        "reviewed_by_ai": False,
        "frames_reviewed": False,
        "reason": (
            "No AI provider configured in this environment "
            "(VIKARA_DIRECTOR_PROVIDER unset); run_creative_review requires a "
            "provider. Rendered frames and the contact sheet are provided for "
            "human review instead."
        ),
        "scorecard": None,
        "contact_sheet": str(contact_sheet) if contact_sheet else None,
        "sampled_frames": [str(frame) for frame in frames],
    }
    (qa_dir / "creative_report.json").write_text(
        json.dumps(creative_report, indent=2), encoding="utf-8"
    )

    timeline = build_timeline(spec)
    summary = {
        "topic": name,
        "title": spec.title,
        "profile": profile,
        "scene_count": len(spec.scenes),
        "families": [scene.type for scene in spec.scenes],
        "duration_seconds": round(timeline.total_seconds, 2),
        "output_file": result["output_file"],
        "output_checksum": result["output_checksum"],
        "probed": result["probed"],
        "narration_provider": audio["narration_provider"],
        "narration_segments": len(audio["segments"]),
        "tone": audio["tone"],
        "delivery_voice": audio["delivery_voice"],
        "sync": audio["sync"],
        "captions": audio["captions"]["srt"] if audio.get("captions") else None,
        "technical_qa_passed": technical["passed"],
        "technical_failures": technical["failures"],
    }
    (output_dir / "showcase_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="standard")
    parser.add_argument("--base", default="data/showcase")
    parser.add_argument("--only", default=None, choices=sorted(SHOWCASE_SPECS))
    parser.add_argument("--tone", default="energetic")
    args = parser.parse_args()

    from engine.audio.tones import resolve_tone

    resolve_tone(args.tone)

    profile = normalise_profile(args.profile)
    base_dir = REPO_ROOT / args.base
    base_dir.mkdir(parents=True, exist_ok=True)

    names = [args.only] if args.only else sorted(SHOWCASE_SPECS)
    all_ok = True
    for name in names:
        spec = SHOWCASE_SPECS[name]()
        print(f"Rendering showcase topic {name!r} ({profile})...", flush=True)
        summary = render_one(name, spec, base_dir, profile, args.tone)
        print(json.dumps(summary, indent=2), flush=True)
        if not summary["technical_qa_passed"]:
            all_ok = False
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
