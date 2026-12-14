import json
from creator_studio.local_media import local_candidates

def test_studio_manifest(tmp_path):
    (tmp_path/"studio.png").write_bytes(b"test")
    item=dict(file="studio.png",tags="smart glasses",source="original:studio",photographer="Creator Studio AI",license="original",visual_type="studio_3d")
    manifest=tmp_path/"manifest.json"
    manifest.write_text(json.dumps([item]))
    assert local_candidates(tmp_path,"smart glasses")[0]["visual_type"]=="studio_3d"
    item["license"]="CC0"
    manifest.write_text(json.dumps([item]))
    assert not local_candidates(tmp_path,"smart glasses")
