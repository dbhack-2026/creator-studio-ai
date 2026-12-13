"""Real, storage-free Full HD smoke test; no external media or model calls."""
import json
import shutil
import subprocess

from creator_studio.engine import render


def test_full_hd_two_scene_export(tmp_path, monkeypatch):
    for binary in ("ffmpeg", "ffprobe"):
        assert shutil.which(binary), f"Missing required binary: {binary}"
    assert shutil.which("espeak-ng") or shutil.which("espeak")
    monkeypatch.delenv("CREATOR_CLOUD", raising=False)
    monkeypatch.delenv("CREATOR_PROFILE", raising=False)
    project = {"title": "Full HD smoke test", "tts": "espeak", "stock": False,
               "scenes": [
                   {"heading": "First scene", "narration": "A new idea.", "visual": "chip"},
                   {"heading": "Second scene", "narration": "A different view.", "visual": "network"},
               ]}
    result = render(project, tmp_path, resolution=1080)
    assert (result["width"], result["height"]) == (1080, 1920)
    assert result["quality"]["pixel_format"] == "yuv420p"
    assert result["quality"]["video_codec"] == "h264"
    assert result["quality"]["audio_codec"] == "aac"
    assert result["warnings"] == []
    assert len(list(tmp_path.glob("segment-*.mp4"))) == 2
    captions = (tmp_path / "captions.srt").read_text()
    assert "A new idea." in captions and "A different view." in captions
    assert captions.count("-->") == 2
    video = tmp_path / "final.mp4"
    probe = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_streams", "-of", "json", str(video)
    ], text=True, timeout=30))
    stream = next(s for s in probe["streams"] if s["codec_type"] == "video")
    assert stream["avg_frame_rate"] == "30/1"
    assert (stream["width"], stream["height"]) == (1080, 1920)
    # Decode two frames from the same animated scene; motion must change pixels.
    segment = tmp_path / "segment-01.mp4"
    hashes = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(segment), "-vf",
        "select=eq(n\\,0)+eq(n\\,15)", "-fps_mode", "vfr",
        "-an", "-f", "framemd5", "-"
    ], text=True, timeout=60)
    frames = [line.rsplit(",", 1)[-1].strip() for line in hashes.splitlines()
              if line and not line.startswith("#")]
    assert len(frames) == 2 and frames[0] != frames[1]
