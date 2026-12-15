from creator_studio.editorial import review_shots
import pytest

@pytest.mark.parametrize("query,bad", [
    ("smart glasses display", "snow covered car"),
    ("volcanic lava flow", "volcanic resort hotel"),
    ("Kyoto temple garden", "Kyoto bus station"),
])
def test_unrelated_subject(query,bad):
    result = review_shots([{"query":query,"asset_subject":bad}])
    assert result["findings"][0]["code"] == "subject_metadata_mismatch"
    assert not result["semantic_verified"]

def test_repetition_and_missing_evidence():
    shots = [{"query":"river delta","asset_subject":"river delta aerial","asset_identity":"x"},
             {"query":"river delta","asset_identity":"x"}]
    result = review_shots(shots)
    assert {f["code"] for f in result["findings"]} == {"repeated_asset","subject_unverified"}
    assert result["requires_human_review"]

@pytest.mark.parametrize("subjects", [("chip", "display"), ("volcano", "lava"), ("temple", "garden")])
def test_adjacent_composition_repeat(subjects):
    shots = [{"query": q, "asset_subject": q, "asset_identity": q, "composition_id": "centered-wide"} for q in subjects]
    result = review_shots(shots)
    assert result["composition_coverage"] == 1.0
    assert result["composition_diversity"] == 0.5
    assert result["findings"] == [{"scene_index": 1, "code": "adjacent_composition_repeat"}]
    shots[1]["composition_id"] = "macro-detail"
    assert review_shots(shots)["composition_diversity"] == 1.0
    assert not review_shots(shots)["findings"]

def test_missing_composition_is_not_verified():
    result = review_shots([{"query": "river", "asset_subject": "river"}])
    assert result["composition_coverage"] == 0.0
    assert result["composition_diversity"] is None
