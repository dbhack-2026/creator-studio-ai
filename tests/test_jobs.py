import pytest
from creator_studio.jobs import folder_for

def test_job_path_guard():
    for job_id in ("../secret","a"*31,"g"*32):
        with pytest.raises(ValueError):
            folder_for(job_id)

def test_interrupted_job(tmp_path,monkeypatch):
    from creator_studio import jobs
    from creator_studio.engine import atomic_json
    monkeypatch.setattr(jobs,"ROOT",tmp_path)
    job_id="a"*32
    folder=tmp_path/job_id
    folder.mkdir()
    atomic_json(folder/"status.json",{"id":job_id,"state":"running"})
    assert jobs.status(job_id)["state"]=="interrupted"

def test_worker_success(tmp_path,monkeypatch):
    from creator_studio import jobs
    from creator_studio.engine import atomic_json
    monkeypatch.setattr(jobs,"ROOT",tmp_path)
    job_id="c"*32
    folder=tmp_path/job_id
    folder.mkdir()
    atomic_json(folder/"status.json",{"id":job_id,"state":"queued"})
    monkeypatch.setattr(jobs,"render",lambda spec,folder:{"duration":2})
    jobs._worker(job_id,folder,{})
    assert jobs.status(job_id)["state"]=="completed"

def test_worker_failure(tmp_path,monkeypatch):
    from creator_studio import jobs
    from creator_studio.engine import atomic_json
    monkeypatch.setattr(jobs,"ROOT",tmp_path)
    job_id="d"*32
    folder=tmp_path/job_id
    folder.mkdir()
    atomic_json(folder/"status.json",{"id":job_id,"state":"queued"})
    def fail(*args):
        raise RuntimeError("render failed")
    monkeypatch.setattr(jobs,"render",fail)
    jobs._worker(job_id,folder,{})
    assert jobs.status(job_id)["state"]=="failed"
