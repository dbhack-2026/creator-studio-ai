import pytest
from fastapi.testclient import TestClient
from creator_studio.api import app
from creator_studio.planner import plan_story
from creator_studio.mcp_server import draft_storyboard

def test_draft():
    d=plan_story("Future smartphones",["Modern phones already run small AI models."])
    assert len(d["project"]["scenes"])==4
    assert d["project"]["scenes"][1]["narration"]=="Modern phones already run small AI models."
    assert sum(len(s["narration"].split()) for s in d["project"]["scenes"])<=70
    assert d["metadata"]["research_verified"] is False
    assert draft_storyboard("Robots")["metadata"]["review_required"]

def test_api():
    c=TestClient(app)
    assert c.post("/storyboard",json={"topic":"AI glasses"}).status_code==200
    assert c.post("/storyboard",json={"topic":" "}).status_code==400
    with pytest.raises(ValueError):
        plan_story("Robots",["word "*17])
