from creator_studio.engine import timed_captions

def test_neural_chunk_timing():
    captions, index, measured = timed_captions("First phrase. Second phrase.",
        [("First phrase.",1.0),("Second phrase.",3.0)], 2.0,4.1,1)
    assert measured and index == 3
    assert "00:00:02,000 --> 00:00:03,000" in captions[0]
    assert "00:00:03,000 --> 00:00:06,000" in captions[1]

def test_mismatch_falls_back_without_losing_text():
    captions, index, measured = timed_captions("First phrase. Second phrase.",
        [("Unrelated",1.0)],0,4,1)
    assert not measured
    assert "First phrase." in " ".join(captions)
    assert "Second phrase." in " ".join(captions)
