import pytest
from pydantic import ValidationError

from openmontage.schemas import JobSpec


def payload():
    return {"job_id": "pilot_001", "title": "Corridor test", "scenes": [{
        "id": "scene_001", "duration_frames": 60, "environment": "corridor",
        "characters": [{"id": "lead", "action": "walk"}]
    }]}


def test_fixed_portrait_contract():
    job = JobSpec.model_validate(payload())
    assert (job.width, job.height, job.fps, job.total_frames) == (1080, 1920, 30, 60)


def test_unknown_executable_fields_rejected():
    data = payload()
    data["script"] = "arbitrary code"
    with pytest.raises(ValidationError):
        JobSpec.model_validate(data)


def test_duplicate_scene_ids_rejected():
    data = payload()
    data["scenes"].append(data["scenes"][0])
    with pytest.raises(ValidationError):
        JobSpec.model_validate(data)


def test_runtime_over_ninety_seconds_rejected():
    data = payload()
    data["scenes"] = [{"id": f"s{i}", "duration_frames": 90, "environment": "corridor",
                       "characters": [{"id": "lead"}]} for i in range(31)]
    with pytest.raises(ValidationError):
        JobSpec.model_validate(data)


def test_caption_must_fit_scene():
    data = payload()
    data["scenes"][0]["captions"] = [{"text": "late", "start_frame": 50, "end_frame": 70}]
    with pytest.raises(ValidationError):
        JobSpec.model_validate(data)
