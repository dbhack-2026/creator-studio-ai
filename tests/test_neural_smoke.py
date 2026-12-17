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


@pytest.mark.skipif(os.getenv("CREATOR_REAL_KOKORO") != "1", reason="opt-in model download")
def test_neural_documentary_duration(tmp_path):
    from creator_studio.engine import render
    scenes = [
        ("The question", "Imagine leaving your phone at home, yet still finding directions, reading messages, and capturing a moment without reaching into your pocket.", "orbit"),
        ("The interface", "Smart glasses could make information available while your hands stay free. But a useful interface must know when to stay quiet.", "network"),
        ("The engineering", "Battery life, heat, display brightness, and comfortable frames all compete for space. A tiny device must balance these demands.", "chip"),
        ("The tradeoff", "Privacy matters too. A camera worn on your face changes how people around you experience a conversation.", "horizon"),
        ("The future", "Perhaps glasses will not replace every phone. Instead, they could change which tasks need a screen, and which do not.", "orbit"),
    ]
    result = render({"title":"Could glasses replace your phone?", "format":"vertical",
        "voice":"af_heart", "tts":"kokoro", "stock":False,
        "scenes":[{"heading":h,"narration":n,"visual":v} for h,n,v in scenes]}, tmp_path, 1080)
    assert 30 <= result["duration"] <= 60
    assert (result["width"], result["height"]) == (1080,1920)
    assert len(result["visual_sources"]) == 5
    assert result["narration_engine"] == "kokoro"
    assert "placeholder_illustrations" in result["quality_review"]["blockers"]
    assert (tmp_path/"final.mp4").stat().st_size > 100000
    print("Documentary render:", result["duration"], "seconds; preview visuals only")


@pytest.mark.skipif(os.getenv("CREATOR_REAL_KOKORO") != "1", reason="opt-in model download")
def test_neural_curated_photo_render(tmp_path, monkeypatch):
    import json
    from PIL import Image, ImageDraw
    from creator_studio.engine import render
    media = tmp_path / "media"
    media.mkdir()
    manifest = []
    for i, color in enumerate(((20,40,90),(100,30,50))):
        image = Image.new("RGB",(720,1280),color)
        ImageDraw.Draw(image).ellipse((100,300,620,820),fill=(210,180,100))
        name = f"original-{i}.png"
        image.save(media/name)
        manifest.append({"file":name,"license":"original","source":f"test-original-{i}",
                         "photographer":"test fixture","tags":f"scene{i}"})
    (media/"manifest.json").write_text(json.dumps(manifest))
    monkeypatch.setenv("CREATOR_LOCAL_MEDIA",str(media))
    result = render({"title":"Curated media regression","format":"vertical","voice":"af_heart",
        "tts":"kokoro","stock":True,"scenes":[
        {"heading":"First","narration":"A different image for every scene.","query":"scene0"},
        {"heading":"Second","narration":"Original assets retain their attribution.","query":"scene1"}]},
        tmp_path/"render",1080)
    assert [v["kind"] for v in result["visual_sources"]] == ["original_illustration","original_illustration"]
    assert len(result["credits"]) == 2
    assert all(c["license"] == "original" for c in result["credits"])
    assert "placeholder_illustrations" not in result["quality_review"]["blockers"]


@pytest.mark.skipif(os.getenv("CREATOR_REAL_KOKORO") != "1" or os.getenv("CREATOR_REAL_FINISH") != "1", reason="opt-in integrated render")
def test_neural_remotion_documentary(tmp_path):
    import json
    import subprocess
    from pathlib import Path
    import numpy as np
    from creator_studio.engine import render
    rows = [
        ("The question", "Imagine leaving your phone at home, yet still finding directions, reading messages, and capturing a moment without reaching into your pocket.", "orbit"),
        ("The interface", "Smart glasses could make information available while your hands stay free. But a useful interface must know when to stay quiet.", "network"),
        ("The engineering", "Battery life, heat, display brightness, and comfortable frames all compete for space. A tiny device must balance these demands.", "chip"),
        ("The tradeoff", "Privacy matters too. A camera worn on your face changes how people around you experience a conversation.", "horizon"),
        ("The future", "Perhaps glasses will not replace every phone. Instead, they could change which tasks need a screen, and which do not.", "orbit"),
    ]
    result = render({"title": "Could glasses replace your phone?", "format": "vertical",
        "voice": "af_heart", "tts": "kokoro", "stock": False,
        "scenes": [{"heading": h, "narration": n, "visual": v} for h,n,v in rows]}, tmp_path, 1080)
    assert result["narration_engine"] == "kokoro"
    assert 30 <= result["duration"] <= 60
    worker = Path(__file__).resolve().parents[1] / "remotion-worker" / "render.mjs"
    output = tmp_path / "finished.mp4"
    subprocess.run(["node", str(worker), str(tmp_path / "final.mp4"), str(output),
                    "Could glasses replace your phone?"], check=True, timeout=900)
    info = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams",
        "-show_format", "-of", "json", str(output)]))
    assert 30 <= float(info["format"]["duration"]) <= 60
    assert any(s["codec_name"] == "h264" and s["width"] == 1080 and s["height"] == 1920 for s in info["streams"])
    assert any(s["codec_name"] == "aac" for s in info["streams"])
    audio = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(output),
        "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"])
    samples = np.frombuffer(audio, dtype="<f4")
    assert np.isfinite(samples).all()
    assert np.sqrt(np.mean(samples ** 2)) > 0.001
    assert output.stat().st_size > 100000
    from creator_studio.quality import inspect_audio
    measurement = inspect_audio(output)
    assert measurement["integrated_lufs"] is not None
    assert measurement["true_peak_dbtp"] is not None
    print("Measured finished audio:", measurement)
    print("Integrated neural preview:", info["format"]["duration"], "seconds; placeholder visuals; no upload")


@pytest.mark.skipif(os.getenv("CREATOR_REAL_KOKORO") != "1", reason="opt-in model download")
def test_hybrid_kokoro_preflight(tmp_path):
    """Exercise the real hybrid voice and production speech path, not an import-only check."""
    import numpy as np
    import soundfile as sf
    from kokoro import KPipeline
    from creator_studio.engine import speak

    pipeline = KPipeline(lang_code="a", device="cpu")
    cases = (
        ("technology", "A small battery supplies power to a processor."),
        ("science", "Molten rock rises through fractures in the Earth's crust."),
        ("travel", "The mountain railway carries passengers to the next station."),
    )
    for topic, narration in cases:
        path = tmp_path / f"{topic}.wav"
        timings = speak(narration, path, "kokoro", "af_heart", pipeline=pipeline)
        samples, rate = sf.read(path)
        assert rate == 24000 and samples.ndim == 1
        assert np.isfinite(samples).all()
        seconds = samples.size / rate
        rms = float(np.sqrt(np.mean(samples ** 2)))
        assert 0.5 < seconds < 15 and rms > 0.001
        assert timings and abs(sum(length for _, length in timings) - seconds) < 0.05
        print(f"Kokoro af_heart {topic}: {seconds:.3f}s, RMS={rms:.5f}")
