import wave
import pytest
from creator_studio.original_score import generate
from creator_studio.audio_mix import music_config

def test_original_score_deterministic_and_credited(tmp_path):
    a = generate(tmp_path/"a", 2)
    b = generate(tmp_path/"b", 2)
    assert a.read_bytes() == b.read_bytes()
    with wave.open(str(a)) as f:
        assert f.getnframes() == 48000
        assert f.getframerate() == 24000
        assert any(f.readframes(48000))
    path, credit = music_config(a.parent)
    assert path == a
    assert credit["license"] == "original"

@pytest.mark.parametrize("seconds", [0, 61, 1.5])
def test_score_duration_bound(tmp_path, seconds):
    with pytest.raises(ValueError):
        generate(tmp_path, seconds)
