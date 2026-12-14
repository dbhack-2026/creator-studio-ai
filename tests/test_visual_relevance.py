from creator_studio.commons import relevance

def test_subject_relevance():
    assert relevance("smart glasses display", "File:Smart glasses display.jpg") == 1
    assert relevance("smart glasses display", "File:Glasses.jpg") < 1
    assert relevance("smart glasses display", "File:Ocean.jpg") == 0
