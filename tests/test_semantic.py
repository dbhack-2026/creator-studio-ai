import pytest
from creator_studio.semantic import assess_image

class FakeVerifier:
    def __init__(self, score):
        self.value = score
    def score(self, image, query):
        return self.value

@pytest.mark.parametrize("query", ["smart glasses display", "volcanic lava flow", "Kyoto temple garden"])
def test_score_policy(query):
    assert assess_image(None, query, FakeVerifier(.35))["accepted"]
    assert not assess_image(None, query, FakeVerifier(.12))["accepted"]

@pytest.mark.parametrize("value", [float("nan"), float("inf"), 2])
def test_invalid_score(value):
    assert not assess_image(None, "subject", FakeVerifier(value))["accepted"]

def test_missing_query():
    assert not assess_image(None, "", FakeVerifier(.9))["accepted"]


def test_original_assets_use_manifest_not_photo_gate():
    from creator_studio.semantic import requires_pixel_gate
    assert not requires_pixel_gate({"license": "original", "provider": "local"})
    assert requires_pixel_gate({"license": "cc0", "provider": "local"})
    assert requires_pixel_gate({"license": "original", "provider": "commons"})
    assert requires_pixel_gate({})


@pytest.mark.parametrize("query,narration", [
    ("smart glasses", "Wearable displays overlay directions in the field of view"),
    ("volcano", "Molten lava flows from an active volcanic vent"),
    ("Kyoto", "Visitors walk through a historic temple garden"),
])
def test_editorial_gate_rejects_keyword_only_matches(query, narration):
    from creator_studio.semantic import assess_editorial_image
    class ContextVerifier:
        def score(self, image, text):
            return .35 if text == query else .12
    assert not assess_editorial_image(None, query, narration, ContextVerifier())["accepted"]
    assert assess_editorial_image(None, query, narration, FakeVerifier(.35))["accepted"]

def test_editorial_gate_missing_context_fails_closed():
    from creator_studio.semantic import assess_editorial_image
    assert not assess_editorial_image(None, "subject", "", FakeVerifier(.35))["accepted"]
