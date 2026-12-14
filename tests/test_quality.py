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
    assert 'FontSize=11' in caption_filter(True)
    assert 'MarginV=30' in caption_filter(False)
