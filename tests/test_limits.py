import pytest
from creator_studio.limits import reserve, admit, clean_intermediates

def test_persistent_quota(tmp_path):
    reserve(tmp_path,"renders",2)
    reserve(tmp_path,"renders",2)
    with pytest.raises(RuntimeError):
        reserve(tmp_path,"renders",2)
    reserve(tmp_path,"stock",1)

def test_scene_and_word_limit(tmp_path,monkeypatch):
    monkeypatch.setenv("CREATOR_CLOUD","1")
    spec={"tts":"espeak","scenes":[{"narration":"word"}]*13}
    with pytest.raises(ValueError):
        admit(tmp_path,spec)

def test_cleanup_keeps_outputs(tmp_path):
    for name in ["final.mp4","captions.srt","status.json","voice-01.wav"]:
        (tmp_path/name).write_text("x")
    clean_intermediates(tmp_path)
    assert (tmp_path/"final.mp4").exists()
    assert not (tmp_path/"voice-01.wav").exists()
