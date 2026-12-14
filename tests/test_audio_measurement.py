import subprocess
from unittest.mock import patch
from creator_studio.quality import inspect_audio

def test_audio_measurement(tmp_path):
    for loudness, peak, expected in [("-16.2", "-1.4", True), ("-inf", "-inf", False), ("-28", "-2", False), ("-16", "0.2", False)]:
        stderr = '{"input_i":"'+loudness+'","input_tp":"'+peak+'"}'
        with patch("creator_studio.quality.subprocess.run", return_value=subprocess.CompletedProcess([],0,"",stderr)):
            result = inspect_audio(tmp_path/"video.mp4")
        assert result["passes"] is expected
