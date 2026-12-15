import pytest
from creator_studio.storycraft import caption_blocks, caption_text, scene_palette
from creator_studio.engine import captions_for
from creator_studio.quality import scene_filter


def test_caption_blocks_preserve_words_and_prefer_punctuation():
    text = "Start here. This is a longer phrase with an important final point."
    groups = caption_blocks(text)
    assert groups[0] == ["Start", "here."]
    assert [word for group in groups for word in group] == text.split()
    assert all(len(group) <= 6 for group in groups)
    assert all(len(" ".join(group)) <= 48 for group in groups)


def test_caption_escaping_and_wrapping():
    output = caption_text(["<tag>", "{override}", r"\N", "some", "more", "words"])
    assert not any(char in output for char in "<>{}\\")
    assert max(map(len, output.splitlines())) <= 26


def test_caption_timing_and_empty_input():
    cues, next_id = captions_for("First sentence. Second sentence here!", 2.0, 5.0, 3)
    assert len(cues) == 2 and next_id == 5
    assert "00:00:02,000 --> 00:00:04,000" in cues[0]
    assert "00:00:04,000 --> 00:00:07,000" in cues[1]
    assert captions_for("", 0, 2, 1) == ([], 1)


def test_motion_and_palettes_are_deterministic():
    assert len({scene_filter(360, 640, True, i, 3) for i in range(4)}) == 4
    assert len({scene_palette(i) for i in range(1, 5)}) == 4
    assert scene_palette(1) == scene_palette(5)
    assert "zoompan" not in scene_filter(640, 360, False, 3, 2)


@pytest.mark.parametrize("words,chars", [(0, 48), (6, 0)])
def test_invalid_limits(words, chars):
    with pytest.raises(ValueError):
        caption_blocks("test", words, chars)


@pytest.mark.parametrize("query", ["smart glasses display", "volcanic lava flow", "Kyoto temple garden"])
def test_visual_query_variants_preserve_subject(query):
    from creator_studio.storycraft import visual_query_variants
    variants = visual_query_variants(query)
    assert len(variants) == 2
    assert all(query in variant for variant in variants)
    assert visual_query_variants("") == []
