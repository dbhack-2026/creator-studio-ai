import subprocess
import shutil
import pytest
from creator_studio.audio_mix import mix_filter

@pytest.mark.skipif(not shutil.which("ffmpeg"),reason="ffmpeg required")
def test_ducking_filter_executes(tmp_path):
    out=tmp_path/"mix.wav"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","sine=frequency=440:duration=2",
        "-f","lavfi","-i","sine=frequency=220:duration=2","-filter_complex",mix_filter(2),
        "-map","[out]",str(out)],check=True,timeout=30)
    assert out.stat().st_size > 1000
