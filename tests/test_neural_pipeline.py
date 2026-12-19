"""Model-free regression tests; no neural weights or external calls."""
import sys
from types import SimpleNamespace
import pytest
from creator_studio import engine

def test_job_reuses_pipeline(tmp_path, monkeypatch):
    created, used, mastered = [], [], []
    def factory(**kwargs):
        obj = object()
        created.append((kwargs, obj))
        return obj
    monkeypatch.setitem(sys.modules, "kokoro", SimpleNamespace(KPipeline=factory))
    monkeypatch.delenv("CREATOR_CLOUD", raising=False)
    monkeypatch.delenv("CREATOR_PROFILE", raising=False)
    monkeypatch.setattr(engine, "speak", lambda *a, **kw: used.append(kw["pipeline"]))
    monkeypatch.setattr(engine, "duration", lambda *a: 1.0)
    monkeypatch.setattr(engine, "card", lambda *a: None)
    monkeypatch.setattr(engine, "run", lambda *a, **kw: "")
    monkeypatch.setattr(engine, "inspect_export", lambda *a: {"duration": 2.0})
    def master(path, width, height):
        mastered.append((path, width, height))
        audio = {"integrated_lufs": -16.0, "true_peak_dbtp": -2.0, "passes": True}
        return {"status": "passed", "before": audio, "after": audio, "attempted": False}
    # The encoder is mocked and creates no MP4; isolate the new I/O boundary.
    monkeypatch.setattr(engine, "master_export_audio", master)
    spec = {"title":"Demo", "tts":"kokoro", "scenes":[{"narration":"One."},{"narration":"Two."}]}
    first = engine.render(spec, tmp_path/"first")
    second = engine.render(spec, tmp_path/"second")
    assert mastered == [(tmp_path/"first"/"final.mp4", 1080, 1920),
                        (tmp_path/"second"/"final.mp4", 1080, 1920)]
    assert first["audio_mastering"]["after"]["passes"]
    assert second["audio_mastering"]["after"]["passes"]
    assert len(created) == 2
    assert created[0][0] == {"lang_code":"b", "device":"cpu"}
    assert used == [created[0][1]]*2 + [created[1][1]]*2

@pytest.mark.parametrize("samples", [[], [0.0, 0.0], [float("nan")], [[0.2]]])
def test_reject_invalid_audio(tmp_path, monkeypatch, samples):
    # Tiny stand-ins exercise the validation path without optional dependencies.
    class Array:
        def __init__(self, values):
            self.values = values
            self.ndim = 2 if values and isinstance(values[0], list) else 1
            self.size = len(values)
    class Mask:
        def __init__(self, values): self.values = values
        def __gt__(self, threshold): return [abs(x)>threshold for x in self.values]
    import math
    np = SimpleNamespace(asarray=Array, isfinite=lambda a: SimpleNamespace(all=lambda: all(math.isfinite(x) for x in a.values)),
        concatenate=lambda chunks: Array([x for c in chunks for x in c.values]),
        abs=lambda a: Mask(a.values), any=any)
    monkeypatch.setitem(sys.modules, "numpy", np)
    monkeypatch.setitem(sys.modules, "soundfile", SimpleNamespace(write=lambda *a: pytest.fail("invalid audio written")))
    with pytest.raises(RuntimeError):
        engine.speak("Test", tmp_path/"voice.wav", "kokoro", "bm_george", pipeline=lambda *a, **kw: [(None,None,samples)])
