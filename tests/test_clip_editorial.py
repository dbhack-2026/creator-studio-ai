import pytest
from creator_studio.semantic import assess_editorial_clip

class Verifier:
    def score(self, frame, query):
        return frame.get(query, 0.0)

@pytest.mark.parametrize("subject,narration",[
    ("smart glasses","hands free navigation"),
    ("volcano","lava cools into rock"),
    ("railway","mountain travel"),
])
def test_clip_rejects_irrelevant_middle_or_tail(subject,narration):
    good={subject:.35,narration:.30}
    bad={subject:.35,narration:.05}
    assert assess_editorial_clip([good]*3,subject,narration,Verifier())["accepted"]
    for i in range(3):
        frames=[good]*3
        frames[i]=bad
        assert not assess_editorial_clip(frames,subject,narration,Verifier())["accepted"]
    assert not assess_editorial_clip([good],subject,narration,Verifier())["accepted"]
