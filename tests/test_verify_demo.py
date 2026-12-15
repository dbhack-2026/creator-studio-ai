import hashlib
import json
import pytest
from creator_studio.verify_demo import verify

@pytest.fixture
def accepted(tmp_path):
    data = b"test fixture, not an actual video"
    (tmp_path / "final.mp4").write_bytes(data)
    receipt = {"file": "final.mp4", "bytes": len(data),
               "sha256": hashlib.sha256(data).hexdigest(),
               "technical_acceptance": True, "narration": "kokoro"}
    (tmp_path / "acceptance.json").write_text(json.dumps(receipt))
    return tmp_path

def test_valid_integrity(accepted):
    assert verify(accepted) == accepted / "final.mp4"

def test_same_size_corruption(accepted):
    path = accepted / "final.mp4"
    path.write_bytes(b"x" * path.stat().st_size)
    with pytest.raises(ValueError, match="checksum"):
        verify(accepted)

def test_truncated(accepted):
    (accepted / "final.mp4").write_bytes(b"x")
    with pytest.raises(ValueError, match="size"):
        verify(accepted)

def test_path_escape(accepted):
    path = accepted / "acceptance.json"
    receipt = json.loads(path.read_text())
    receipt["file"] = "../final.mp4"
    path.write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="filename"):
        verify(accepted)
