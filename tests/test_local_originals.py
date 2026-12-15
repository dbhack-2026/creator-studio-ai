import os
from unittest.mock import patch
import pytest
from creator_studio.local_originals import prepare_originals

def test_originals_restore_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("CREATOR_STUDIO_MEDIA", "previous")
    monkeypatch.delenv("CREATOR_LOCAL_MEDIA", raising=False)
    with patch("creator_studio.local_originals.subprocess.run") as run, patch("creator_studio.concept_media.generate") as generate:
        with pytest.raises(RuntimeError):
            with prepare_originals(tmp_path):
                assert os.environ["CREATOR_STUDIO_MEDIA"] == str(tmp_path / "studio")
                assert os.environ["CREATOR_LOCAL_MEDIA"] == str(tmp_path / "concepts")
                raise RuntimeError("render failure")
        assert run.call_args.kwargs["check"]
        generate.assert_called_once_with(tmp_path / "concepts")
    assert os.environ["CREATOR_STUDIO_MEDIA"] == "previous"
    assert "CREATOR_LOCAL_MEDIA" not in os.environ


def test_bounded_animation_profiles():
    from creator_studio.local_originals import animation_settings
    import pytest
    assert animation_settings("draft") == (540, 960, 12)
    assert animation_settings("editorial") == (720, 1280, 18)
    with pytest.raises(ValueError):
        animation_settings("unbounded")
