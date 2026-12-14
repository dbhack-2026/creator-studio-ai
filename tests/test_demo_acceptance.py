import pytest
from creator_studio.demo_acceptance import validate_demo

def report():
    return {"narration_engine":"kokoro","quality_review":{"blockers":[]},
            "visual_sources":[{"kind":k} for k in ["original_3d"]*4+["licensed_photo"]*6+["original_illustration"]]}

def test_hybrid_acceptance():
    validate_demo(report(), {"duration":40.868}, {"passes":True})

@pytest.mark.parametrize("kind", ["editorial_illustration","stock_footage"])
def test_reject_placeholder_or_insufficient_studio(kind):
    r=report()
    if kind=="editorial_illustration":
        r["visual_sources"][-1]["kind"]=kind
    else:
        for s in r["visual_sources"]: s["kind"]=kind
    with pytest.raises(ValueError):
        validate_demo(r, {"duration":40}, {"passes":True})

def test_reject_non_neural():
    r=report()
    r["narration_engine"]="espeak"
    with pytest.raises(ValueError):
        validate_demo(r, {"duration":40}, {"passes":True})
