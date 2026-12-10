"""Export brand tokens to the renderer-consumable JSON document.

Usage: python -m engine.creative.export [brand] [version] [output_path]

The checked-in file under remotion/src/brand/ is generated output; CI fails if
it drifts from the brand configuration.
"""

from __future__ import annotations

import sys
from pathlib import Path

from engine.creative.brand import brand_tokens_json, load_brand

DEFAULT_OUTPUT = Path(__file__).resolve().parents[2] / "remotion" / "src" / "brand" / "loop_lore.v1.json"


def export_tokens(brand: str = "loop_lore", version: str = "1", output: Path = DEFAULT_OUTPUT) -> Path:
    tokens = load_brand(brand, version)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(brand_tokens_json(tokens), encoding="utf-8")
    return output


def main(argv: list[str]) -> int:
    brand = argv[1] if len(argv) > 1 else "loop_lore"
    version = argv[2] if len(argv) > 2 else "1"
    output = Path(argv[3]) if len(argv) > 3 else DEFAULT_OUTPUT
    path = export_tokens(brand, version, output)
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
