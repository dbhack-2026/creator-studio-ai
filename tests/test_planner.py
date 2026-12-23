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


def test_source_provenance():
    fact = "A supplied claim."
    url = "https://example.org/research"
    for draft in (plan_story("Robots", [fact], [url]), draft_storyboard("Robots", [fact], [url])):
        assert draft["metadata"]["provenance"] == [{"scene_index": 1, "claim": fact, "source_url": url, "verification": "unverified"}]
        assert draft["metadata"]["research_verified"] is False
    assert plan_story("Robots", [fact])["metadata"]["provenance"][0]["source_url"] is None
    response = TestClient(app).post("/storyboard", json={"topic": "Robots", "facts": [fact], "source_urls": [url]})
    assert response.status_code == 200
    assert response.json()["metadata"]["provenance"][0]["source_url"] == url

@pytest.mark.parametrize("urls", [["file:///etc/passwd"], ["https://user:secret@example.org"], ["https://"], ["https://example.org/a b"], ["https://example.org", "https://example.com"]])
def test_invalid_source_provenance(urls):
    with pytest.raises(ValueError):
        plan_story("Robots", ["A supplied claim."], urls)


def test_render_source_validation():
    from creator_studio.engine import validate
    from creator_studio.api import Project
    raw = {"title": "Test", "scenes": [{"narration": "Claim.", "source_url": "https://example.org/research"}]}
    spec = validate(Project(**raw).model_dump())
    assert validate(spec)["scenes"][0]["source_url"] == raw["scenes"][0]["source_url"]
    for url in ("file:///etc/passwd", "https://user:secret@example.org", "https://", "https://example.org/a b"):
        raw["scenes"][0]["source_url"] = url
        with pytest.raises(ValueError):
            validate(raw)



def test_studio_direction_api_schema_matches_runtime():
    from typing import Literal, get_args, get_origin
    from creator_studio.api import Graphic
    from creator_studio.studio_schematic import STUDIO_MODELS, STUDIO_CAMERAS
    from creator_studio.motion_design import validate_graphic
    from creator_studio.schematic_motion import MOTIONS

    model_annotation = Graphic.model_fields["studio_model"].annotation
    camera_annotation = Graphic.model_fields["studio_camera"].annotation
    def literal_values(annotation):
        return {value for member in get_args(annotation) if get_origin(member) is Literal
                for value in get_args(member)}
    assert literal_values(model_annotation) == set(STUDIO_MODELS)
    assert literal_values(camera_annotation) == set(STUDIO_CAMERAS)
    assert literal_values(Graphic.model_fields["motion"].annotation) == set(MOTIONS)
    for model in ("spoked_wheel", "turbine_rotor", "gear_pair", "door_open",
                  "door_close", "lid_open", "lid_close"):
        graphic = Graphic(layout="sequence", labels=["A wheel", "rotates in place"],
                          motion=STUDIO_MODELS[model], render_style="studio_3d",
                          studio_model=model, studio_camera="fixed")
        payload = graphic.model_dump(exclude_none=True)
        assert validate_graphic(payload, "A wheel rotates in place.")["studio_model"] == model
    for model in ("lid_tray", "gate_cart"):
        graphic = Graphic(layout="sequence", labels=["First open", "then move", "finally stop"],
                          motion="stage_progression", render_style="studio_3d",
                          studio_model=model, studio_camera="fixed")
        assert validate_graphic(graphic.model_dump(exclude_none=True),
                                "First open, then move, finally stop.")["studio_model"] == model
