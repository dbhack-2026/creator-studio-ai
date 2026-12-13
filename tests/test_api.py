from fastapi.testclient import TestClient
from creator_studio.api import app
from creator_studio import jobs
from creator_studio.engine import atomic_json

client=TestClient(app)

def test_health():
    response=client.get("/health")
    assert response.status_code==200
    assert response.json()["publishing"] is False

def test_invalid_project():
    assert client.post("/jobs",json={"title":"bad","scenes":[]}).status_code==422

def test_missing_job_and_asset(monkeypatch,tmp_path):
    monkeypatch.setattr(jobs,"ROOT",tmp_path)
    assert client.get("/jobs/"+"a"*32).status_code==404
    folder=tmp_path/("b"*32)
    folder.mkdir()
    atomic_json(folder/"status.json",{"id":"b"*32,"state":"completed"})
    assert client.get("/jobs/"+"b"*32+"/video").status_code==404
