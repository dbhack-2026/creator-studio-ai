from creator_studio.concept_media import generate, SUBJECTS
from creator_studio.local_media import local_candidates
from PIL import Image

def test_original_concept_library(tmp_path):
    root = tmp_path / "media"
    generate(root)
    for subject in SUBJECTS:
        item = local_candidates(root, subject)[0]
        assert item["license"] == "original"
        with Image.open(item["url"]) as im:
            assert im.size == (1080, 1920)
    assert len(list(root.glob("*.png"))) == 5
