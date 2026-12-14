"""Opt-in real CPU inference; no model downloads in ordinary tests."""
import os
import pytest

@pytest.mark.skipif(os.getenv("CREATOR_REAL_KOKORO") != "1", reason="opt-in model download")
def test_real_kokoro_cpu(tmp_path):
    import numpy as np
    import soundfile as sf
    from kokoro import KPipeline
    from creator_studio.engine import speak

    pipeline = KPipeline(lang_code="b", device="cpu")
    for i, text in enumerate(("Technology changes how we live.", "The future is worth exploring.")):
        path = tmp_path / f"voice-{i}.wav"
        speak(text, path, "kokoro", "bm_george", pipeline=pipeline)
        samples, rate = sf.read(path)
        assert rate == 24000
        assert samples.ndim == 1
        assert np.isfinite(samples).all()
        assert 0.5 < len(samples) / rate < 20
        assert np.max(np.abs(samples)) > 0.001

@pytest.mark.skipif(os.getenv("CREATOR_REAL_KOKORO") != "1", reason="opt-in model download")
def test_real_kokoro_full_hd(tmp_path):
    import json
    import subprocess
    import numpy as np
    from creator_studio.engine import render

    spec = {"title": "Neural pilot", "format": "vertical", "voice": "bm_george",
            "tts": "kokoro", "stock": False, "scenes": [
                {"heading": "First scene", "narration": "Technology changes how we live."},
                {"heading": "Second scene", "narration": "The future is worth exploring."}]}
    result = render(spec, tmp_path, resolution=1080)
    assert (result["width"], result["height"]) == (1080, 1920)
    assert 1 < result["duration"] < 40
    assert len(result["provenance"]) == 2
    assert "The future is worth exploring." in " ".join((tmp_path / "captions.srt").read_text().split())
    video = tmp_path / "final.mp4"
    streams = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_streams", "-of", "json", str(video)]))["streams"]
    assert any(s["codec_name"] == "h264" and s["width"] == 1080 and s["height"] == 1920 for s in streams)
    assert any(s["codec_name"] == "aac" for s in streams)
    audio = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(video),
        "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"])
    samples = np.frombuffer(audio, dtype="<f4")
    assert np.isfinite(samples).all()
    assert np.sqrt(np.mean(samples ** 2)) > 0.001

    assert result["narration_engine"] == "kokoro"
    assert result["quality_review"]["status"] == "unreviewed"
    assert result["quality_review"]["blockers"] == ["placeholder_illustrations"]
    assert len(result["visual_sources"]) == 2
