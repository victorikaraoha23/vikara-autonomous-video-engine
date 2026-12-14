from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path

from openmontage.pipeline import render_job
from openmontage.schemas import JobSpec
from openmontage.store import JobStore


def main() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    spec_data = json.loads((repo_root / "examples" / "pilot.json").read_text(encoding="utf-8"))
    spec = JobSpec.model_validate(spec_data)
    with tempfile.TemporaryDirectory(prefix="openmontage-smoke-") as temp:
        data_dir = Path(temp)
        store = JobStore(data_dir / "jobs")
        store.create(spec.job_id, spec.model_dump(mode="json"))
        asyncio.run(render_job(spec, store, data_dir))
        result = store.get(spec.job_id)
        if not result or result["status"] != "succeeded":
            raise SystemExit(f"render smoke test failed: {result}")
        artifact = data_dir / result["artifact_key"]
        if not artifact.is_file() or artifact.stat().st_size < 10_000:
            raise SystemExit("render smoke test produced no usable MP4")
        print(f"Render smoke test passed: {artifact.stat().st_size} bytes")


if __name__ == "__main__":
    main()
