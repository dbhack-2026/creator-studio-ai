import pytest
from creator_studio.quality import frame_duration, scene_filter, caption_filter


def test_frame_rounds_up():
    assert frame_duration(2.321) >= 2.321
    assert frame_duration(0.1) == 1
    with pytest.raises(ValueError):
        frame_duration(float('nan'))


def test_render_settings():
    assert 'zoompan' in scene_filter(360, 640, True)
    assert 'zoompan' not in scene_filter(640, 360, False)
    assert 'MarginV=48' in caption_filter(True)
    assert 'FontSize=13' in caption_filter(True)
    assert 'BorderStyle=3' in caption_filter(True)
    assert 'FontSize=11' in caption_filter(True, 'outline')
    with pytest.raises(ValueError):
        caption_filter(True, 'unknown')
    assert 'MarginV=30' in caption_filter(False)


@pytest.mark.parametrize("variant", range(4))
def test_eased_camera_filter_decodes(variant):
    import shutil
    import subprocess
    if not shutil.which("ffmpeg"):
        pytest.skip("FFmpeg unavailable")
    graph = scene_filter(64, 96, True, variant, 1.0)
    assert "3-2*" in graph
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-xerror", "-filter_threads", "1",
         "-f", "lavfi", "-i", "testsrc2=size=64x96:rate=30",
         "-vf", graph, "-frames:v", "30", "-f", "rawvideo",
         "-pix_fmt", "yuv420p", "-threads", "1", "pipe:1"],
        capture_output=True, check=True, timeout=30)
    assert len(result.stdout) == 64 * 96 * 3 // 2 * 30


def test_editorial_caption_decodes(tmp_path):
    import shutil
    import subprocess
    if not shutil.which("ffmpeg"):
        pytest.skip("FFmpeg unavailable")
    (tmp_path / "captions.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nA clear editorial caption\n")
    for vertical in (True, False):
        size = "180x320" if vertical else "320x180"
        subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-f", "lavfi", "-i",
                        f"color=c=gray:s={size}:r=30", "-vf", caption_filter(vertical),
                        "-frames:v", "1", "-f", "null", "-"], cwd=tmp_path,
                       check=True, capture_output=True, timeout=30)
