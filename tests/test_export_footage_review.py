"""Real encoded fixture pixels; deterministic scoring isolates audit behavior."""
import hashlib
import shutil
import subprocess

import pytest

from creator_studio import web_handoff
from creator_studio.export_footage_review import review_export_footage
from creator_studio.visual_plan import selection_evidence

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg required")


def encode(path, first, second):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    f"color={first}:s=180x320:r=30:d=1", "-f", "lavfi", "-i",
                    f"color={second}:s=180x320:r=30:d=1",
                    "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]",
                    "-map", "[v]", "-c:v", "libx264", "-threads", "1", str(path)], check=True)


class ColorVerifier:
    """Not a semantic model; score only expected fixture pixels, not declarations."""
    def score(self, image, text):
        r, g, b = image.getpixel((image.width // 2, image.height // 2))
        return .5 if r > b + 80 else .05


@pytest.fixture(params=[
    ("microchip", "A microchip processes instructions."),
    ("glacier", "A glacier moves slowly down a valley."),
    ("railway", "A railway connects villages."),
    ("banknote", "A banknote represents money."),
])
def pilot(tmp_path, request):
    query, narration = request.param
    source, actual = tmp_path / "source.mp4", tmp_path / "final.mp4"
    encode(source, "red", "red")
    encode(actual, "red", "blue")
    scene = {"query": query, "narration": narration}
    license = "Mixkit Stock Video Free License"
    entry = dict(provider="web_handoff", kind="video", source="https://mixkit.co/free-stock-video/example-123/",
                 license=license, license_url=web_handoff.RIGHTS[license][1], photographer="Fixture",
                 acquisition="official_download", rights_review="operator_attested",
                 shot_key=web_handoff.shot_key(query,narration), asset_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                 asset_bytes=source.stat().st_size, url=str(source))
    accepted = dict(selection_evidence(entry), scene_index=0, duration_seconds=1, kind="stock_footage",
                    semantic_evidence={"accepted": True})
    other = dict(scene_index=1, duration_seconds=1, kind="original_animated_explainer")
    credits = [{k:entry[k] for k in ("source","license","license_url","photographer")}]
    return actual, [accepted, other], [scene, {}], [entry], credits


def test_export_good_then_wrong_shot(pilot):
    video, shots, scenes, entries, credits = pilot
    report = review_export_footage(video, shots, scenes, entries, credits, ColorVerifier())
    assert report["status"] == "sampled_pass"
    assert report["sampled_pass_screen_fraction"] == .5
    assert not report["rights_verified"] and not report["relevance_verified"]
    # Identical provenance and pre-burn positive declaration, but actual final
    # pixels have switched to the wrong shot.
    encode(video, "blue", "red")
    report = review_export_footage(video, shots, scenes, entries, credits, ColorVerifier())
    assert report["status"] == "rejected"
    assert report["sampled_pass_screen_fraction"] == 0
    assert report["shots"][0]["reason"] == "exported_frame_semantic_gate"


def test_provenance_and_unavailable(pilot):
    video, shots, scenes, entries, credits = pilot
    assert review_export_footage(video, shots, scenes, entries, [], ColorVerifier())["status"] == "rejected"
    assert review_export_footage(video, shots, scenes, entries, credits, None)["status"] == "incomplete"
    assert review_export_footage(video, shots, scenes, [], credits, ColorVerifier())["status"] == "rejected"
    shots[0]["shot_key"] = "0"*64
    assert review_export_footage(video, shots, scenes, entries, credits, ColorVerifier())["status"] == "rejected"
    shots[0]["duration_seconds"] = 2
    assert review_export_footage(video, shots, scenes, entries, credits, ColorVerifier())["status"] == "unavailable"


def test_changed_source_bytes(pilot):
    video, shots, scenes, entries, credits = pilot
    from pathlib import Path
    path = Path(entries[0]["url"])
    content = path.read_bytes()
    path.write_bytes(content[:-1] + bytes([content[-1] ^ 1]))
    report = review_export_footage(video, shots, scenes, entries, credits, ColorVerifier())
    assert report["status"] == "incomplete"
    assert report["sampled_pass_screen_seconds"] == 0


def test_source_correspondence_even_when_semantics_pass(pilot):
    video, shots, scenes, entries, credits = pilot
    class PermissiveVerifier:
        def score(self, image, text):
            return .5
    encode(video, "blue", "red")
    report = review_export_footage(video, shots, scenes, entries, credits, PermissiveVerifier())
    assert report["status"] == "rejected"
    assert report["shots"][0]["reason"] == "source_crop_mismatch"


def test_external_declared_as_original_cannot_disappear(pilot):
    video, shots, scenes, entries, credits = pilot
    shots[0]["kind"] = "original_3d"
    report = review_export_footage(video, shots, scenes, entries, credits, ColorVerifier())
    assert report["status"] == "incomplete"
    assert report["external_screen_seconds"] == 1
    assert report["sampled_pass_screen_fraction"] == 0
