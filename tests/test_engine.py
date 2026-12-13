import shutil
import pytest
from creator_studio.engine import validate, timestamp, captions_for, download_stock, render

def sample():
    return {"title":"Demo","scenes":[{"heading":"Test","narration":"A short test of local narration."}]}

def test_validate():
    assert validate(sample())["format"]=="vertical"
    for change in [{"format":"square"},{"voice":"invalid"},{"scenes":[]},{"tts":"remote"}]:
        with pytest.raises(ValueError):
            validate(sample()|change)

def test_captions():
    assert timestamp(3661.234)=="01:01:01,234"
    entries,index=captions_for("one two three four five six seven",0,7,1)
    assert index==3 and "00:00:07,000" in entries[-1]

def test_url_guard(tmp_path):
    for url in ("http://videos.pexels.com/a","https://localhost/a","https://videos.pexels.com.evil.test/a"):
        with pytest.raises(ValueError):
            download_stock(url,tmp_path/"clip.mp4")

@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe") or not (shutil.which("espeak-ng") or shutil.which("espeak")),reason="Local multimedia binaries required")
def test_real_render(tmp_path):
    result=render(sample(),tmp_path,resolution=360)
    assert (tmp_path/"final.mp4").stat().st_size>1000
    assert (tmp_path/"captions.srt").exists()
    assert result["width"]==360 and result["height"]==640
    assert result["duration"]>0
    assert result["quality"]["video_codec"]=="h264"
    assert result["quality"]["audio_codec"]=="aac"

def test_stock_disabled_without_key(monkeypatch):
    from creator_studio.engine import search_stock
    monkeypatch.delenv("PEXELS_API_KEY",raising=False)
    assert search_stock("technology")==[]
    with pytest.raises(ValueError):
        search_stock("technology","square")


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe") or not (shutil.which("espeak-ng") or shutil.which("espeak")),reason="Local multimedia binaries required")
def test_four_scene_motion_render(tmp_path):
    project = {"title": "Motion and captions", "scenes": [
        {"heading": "Opening", "narration": "Start here. The story begins."},
        {"heading": "Development", "narration": "The next scene moves differently."},
        {"heading": "Contrast", "narration": "A third angle adds rhythm."},
        {"heading": "Conclusion", "narration": "Finish with a clear takeaway."},
    ]}
    result = render(project, tmp_path, resolution=360)
    assert result["quality"]["pixel_format"] == "yuv420p"
    assert (tmp_path / "final.mp4").stat().st_size > 1000
    assert "Finish with a clear takeaway." in " ".join((tmp_path / "captions.srt").read_text().split())
    assert len(list(tmp_path.glob("segment-*.mp4"))) == 4


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe") or not (shutil.which("espeak-ng") or shutil.which("espeak")),reason="Local multimedia binaries required")
def test_compact_profile_real_render(tmp_path, monkeypatch):
    from creator_studio import engine
    monkeypatch.setenv("CREATOR_CLOUD","1")
    monkeypatch.setenv("CREATOR_PROFILE","compact")
    monkeypatch.setattr(engine,"ROOT",tmp_path)
    with pytest.raises(ValueError,match="Compact"):
        render(sample(),tmp_path/"bad",resolution=720)
    result=render(sample(),tmp_path/"good",resolution=360)
    assert result["width"]==360 and result["height"]==640
    assert result["duration"] <= 45
