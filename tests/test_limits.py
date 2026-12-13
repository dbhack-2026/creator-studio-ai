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


def test_compact_monthly_limit_is_atomic(tmp_path):
    import sqlite3
    reserve(tmp_path, "compact", 3, monthly_limit=1)
    with pytest.raises(RuntimeError, match="Monthly"):
        reserve(tmp_path, "compact", 3, monthly_limit=1)
    with sqlite3.connect(tmp_path / "quota.sqlite3") as db:
        assert db.execute("SELECT SUM(used) FROM quota").fetchone()[0] == 2


def test_compact_admission_and_storage(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from creator_studio import limits
    monkeypatch.setenv("CREATOR_CLOUD", "1")
    monkeypatch.setenv("CREATOR_PROFILE", "compact")
    monkeypatch.setattr(limits.shutil, "disk_usage", lambda _: SimpleNamespace(free=100*1024**2))
    spec = {"tts":"espeak", "stock":False, "scenes":[{"narration":"short test"}]}
    for invalid in (dict(spec,stock=True),dict(spec,tts="kokoro"),dict(spec,scenes=spec["scenes"]*5)):
        with pytest.raises(ValueError):
            admit(tmp_path,invalid)
    admit(tmp_path,spec)
    with pytest.raises(RuntimeError,match="Daily"):
        admit(tmp_path,spec)
    with pytest.raises(ValueError):
        limits.stock_admit(tmp_path)
    monkeypatch.setattr(limits.shutil, "disk_usage", lambda _: SimpleNamespace(free=32*1024**2))
    with pytest.raises(RuntimeError,match="Storage limit"):
        limits.storage_check(tmp_path)
