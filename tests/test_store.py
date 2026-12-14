from openmontage.store import JobStore


def test_store_persists_job_state(tmp_path):
    store = JobStore(tmp_path)
    store.create("job_1", {"title": "test"})
    store.update("job_1", status="succeeded", progress=1.0)
    assert store.get("job_1")["progress"] == 1.0
