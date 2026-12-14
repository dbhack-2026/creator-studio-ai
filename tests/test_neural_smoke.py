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
