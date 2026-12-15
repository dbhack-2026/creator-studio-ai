import pytest
from creator_studio.local_originals import replace_animated_asset

@pytest.mark.parametrize("topic", ["technology", "science", "travel"])
def test_reordered_asset(topic):
    target = {"source": topic + ":target", "file": "still.png", "license": "original"}
    other = {"source": topic + ":other", "file": "other.png"}
    for items in ([target, other], [other, target]):
        result = replace_animated_asset(items, target["source"], "motion.mp4", 2.0, topic + ":motion")
        index = items.index(target)
        assert result[index]["file"] == "motion.mp4"
        assert result[index]["license"] == "original"
        assert result[1-index] == other
        assert target["file"] == "still.png"

@pytest.mark.parametrize("items", [[], [{"source": "x"}, {"source": "x"}]])
def test_ambiguous_or_missing_identity(items):
    with pytest.raises(ValueError):
        replace_animated_asset(items, "x", "motion.mp4", 2.0, "motion")
