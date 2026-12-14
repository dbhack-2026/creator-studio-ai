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
    assert len(list(root.glob("*.png"))) == len(SUBJECTS)


def test_every_documentary_query_has_original_fallback(tmp_path):
    from creator_studio.documentary import beats
    root = tmp_path / "media"
    generate(root)
    # Eyeglasses uses a separate studio asset; all other beats have concept fallbacks.
    for _, _, query in beats():
        if query != "eyeglasses":
            assert local_candidates(root, query), query
