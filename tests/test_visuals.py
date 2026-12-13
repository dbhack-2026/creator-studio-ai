from PIL import Image
import pytest
from creator_studio.engine import card, validate
from creator_studio.visuals import VISUALS
from creator_studio.dashboard import DASHBOARD
from creator_studio.api import Scene


def test_illustration_styles_render(tmp_path):
    results = []
    for style in VISUALS:
        p = tmp_path / (style + ".png")
        card(p, "A smarter world", "Demo", (360, 640), 1, style)
        with Image.open(p) as im:
            assert im.size == (360, 640)
            results.append(im.tobytes())
    assert len(set(results)) == len(VISUALS)


def test_visual_style_validation():
    spec = {"title":"Demo","scenes":[{"narration":"Example","visual":"chip"}]}
    assert validate(spec)["scenes"][0]["visual"] == "chip"
    assert Scene(narration="Example",visual="orbit").model_dump()["visual"] == "orbit"
    spec["scenes"][0]["visual"] = "unknown"
    with pytest.raises(ValueError):
        validate(spec)


def test_dashboard_features():
    for value in ("Load example", "Add scene", "Download MP4", "Download captions", "lastJob"):
        assert value in DASHBOARD
