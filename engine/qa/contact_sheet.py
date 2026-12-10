"""Contact sheet: deterministic tiled montage of sampled frames for QA review."""

from __future__ import annotations

import subprocess
from pathlib import Path

from engine.rendering.ffmpeg import _tool_paths

THUMB_WIDTH = 270
THUMB_HEIGHT = 480
PAD = 8


def _black_jpeg(path: Path) -> None:
    ffmpeg, _ = _tool_paths()
    subprocess.run(
        [
            ffmpeg, "-y", "-v", "error",
            "-f", "lavfi", "-i",
            f"color=black:s={THUMB_WIDTH}x{THUMB_HEIGHT}",
            "-frames:v", "1", "-q:v", "3", str(path),
        ],
        capture_output=True, text=True, timeout=120, check=True,
    )


def build_contact_sheet(
    frames: list[Path],
    output_path: Path,
    columns: int = 4,
    max_frames: int = 12,
) -> Path | None:
    """Tile up to max_frames sampled frames into one contact sheet JPEG."""
    frames = [Path(frame) for frame in frames if Path(frame).exists()][:max_frames]
    if not frames:
        return None
    columns = max(1, columns)
    rows = (len(frames) + columns - 1) // columns
    padded = list(frames)
    if len(padded) < rows * columns:
        with_tmp: list[Path] = list(padded)
        filler = output_path.parent / "_filler.jpg"
        _black_jpeg(filler)
        while len(with_tmp) < rows * columns:
            with_tmp.append(filler)
        padded = with_tmp
    ffmpeg, _ = _tool_paths()
    command: list[str] = [ffmpeg, "-y", "-v", "error"]
    for frame in padded:
        command += ["-i", str(frame)]
    scale_chains = "".join(
        f"[{index}:v]scale={THUMB_WIDTH}:{THUMB_HEIGHT}[s{index}];"
        for index in range(len(padded))
    )
    row_layouts = []
    for row in range(rows):
        row_inputs = "".join(f"[s{row * columns + col}]" for col in range(columns))
        label = "" if rows == 1 else f"[r{row}]"
        terminator = ";" if rows > 1 else ""
        row_layouts.append(f"{row_inputs}hstack=inputs={columns}{label}{terminator}")
    if rows == 1:
        filter_complex = scale_chains + "".join(row_layouts)
    else:
        final_inputs = "".join(f"[r{row}]" for row in range(rows))
        filter_complex = scale_chains + "".join(row_layouts) + f"{final_inputs}vstack=inputs={rows}"
    command += ["-filter_complex", filter_complex, "-frames:v", "1", "-q:v", "4", str(output_path)]
    result = subprocess.run(command, capture_output=True, text=True, timeout=300)
    filler = output_path.parent / "_filler.jpg"
    if filler.exists():
        filler.unlink()
    if result.returncode != 0 or not output_path.exists():
        raise RuntimeError(f"Contact sheet failed: {result.stderr[-500:]}")
    return output_path
