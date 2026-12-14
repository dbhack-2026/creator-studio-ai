import sys
from pathlib import Path
from unittest.mock import patch
import pytest
from creator_studio import demo

def test_finish_requires_opt_in(tmp_path, monkeypatch):
    monkeypatch.setenv("CREATOR_CLOUD", "0")
    monkeypatch.delenv("CREATOR_REMOTION_FREE_LICENSE", raising=False)
    monkeypatch.setattr(sys, "argv", ["demo", str(tmp_path / "new"), "--finish"])
    with patch.object(demo, "render") as render:
        with pytest.raises(SystemExit):
            demo.main()
        render.assert_not_called()

def test_finish_invokes_worker(tmp_path, monkeypatch):
    out = tmp_path / "new"
    monkeypatch.setenv("CREATOR_CLOUD", "0")
    monkeypatch.setenv("CREATOR_REMOTION_FREE_LICENSE", "1")
    monkeypatch.setattr(sys, "argv", ["demo", str(out), "--finish"])
    def render(*args):
        out.mkdir()
        (out / "final.mp4").write_bytes(b"fixture")
        return {"duration": 40, "narration_engine": "kokoro", "quality_review": {"blockers": []}}
    def finish(cmd, **kwargs):
        if cmd[0] == "ffmpeg":
            assert "-xerror" in cmd
            assert str(out / "finished.mp4") in cmd
            assert kwargs["check"] is True
            return
        assert cmd[0] == "node"
        assert kwargs["check"] is True
        assert Path(cmd[2]) == out / "final.mp4"
        Path(cmd[3]).write_bytes(b"finished fixture")
    with patch.object(demo, "render", side_effect=render), patch.object(demo.subprocess, "run", side_effect=finish), patch("creator_studio.quality.inspect_export", return_value={"duration": 40}) as inspect, patch("creator_studio.quality.inspect_audio", return_value={"passes": True}):
        demo.main()
        inspect.assert_called_once_with(out / "finished.mp4", 1080, 1920)
    assert (out / "finished.mp4").read_bytes() == b"finished fixture"
