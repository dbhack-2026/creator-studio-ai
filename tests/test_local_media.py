import json
from creator_studio.local_media import local_candidates

def test_curated_media_license_and_path(tmp_path):
    (tmp_path/"clip.mp4").touch()
    (tmp_path/"manifest.json").write_text(json.dumps([
        {"file":"clip.mp4","license":"CC0","source":"original source","photographer":"creator","tags":"smart glasses"},
        {"file":"clip.mp4","license":"unknown","source":"x","photographer":"x","tags":"smart glasses"},
        {"file":"../escape.mp4","license":"CC0","source":"x","photographer":"x","tags":"smart glasses"}
    ]))
    assert len(local_candidates(tmp_path,"smart glasses")) == 1
    assert local_candidates(tmp_path,"smart glasses")[0]["subject"] == "smart glasses"
    assert local_candidates(tmp_path,"ocean") == []


def test_curated_photo_discovery(tmp_path):
    from PIL import Image
    Image.new("RGB",(64,64)).save(tmp_path/"photo.jpg")
    (tmp_path/"manifest.json").write_text(json.dumps([{"file":"photo.jpg","license":"CC-BY-4.0","source":"source","photographer":"artist","tags":"glasses"}]))
    assert local_candidates(tmp_path,"glasses")[0]["kind"] == "image"
