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
