"""Private CPU-only intake of returned LTX-2.5 clips into the directed workflow.

Receipts attest bytes and technical checks, not provider identity, rights,
semantic continuity or editorial approval. No GPU invocation or publication.
"""
import argparse
import io
import json
import tempfile
from pathlib import Path

from PIL import Image

from . import generative_shot as worker, ltx25_story as ltx, video_asset, visual_asset

from .grid_artifact import METHOD
from .shot_transition import _frame, _difference
from .scene_direction import prepare

PROVIDER = "ltx25_external_operator_attested"


def _job_for(direction, bundle):
    job = ltx.load_bundle(bundle)
    d, _ = ltx._scene(direction, job["scene_id"])
    if job["direction_sha256"] != worker._digest(worker._canonical(d)):
        raise ValueError("LTX bundle does not match current direction")
    # Reuse the existing native crop, grid, motion and exposure intake on the
    # two-second directed interval. The extra frame is the continuation anchor.
    return {**job, "seconds": 2, "width": 1280, "height": 720}


def import_result(direction, bundle, source, receipt):
    """Admit only the exact 49-frame profile; stage the original bytes once."""
    job = _job_for(direction, bundle)
    data = video_asset._read(Path(source))
    digest = worker._digest(data)
    # Use a private snapshot for both checks to avoid mixing a file changed
    # between native-profile verification and the existing intake.
    with tempfile.TemporaryDirectory(prefix="ltx25-intake-") as tmp:
        private = Path(tmp)/"source.mp4"
        private.write_bytes(data)
        ltx._last_frame(private, digest)
        return worker._inspect(job, private, PROVIDER, Path(receipt))



def import_worker_result(direction, bundle, run_directory, expected_code_sha, receipt):
    """Route a GitHub-pinned Kaggle return through existing independent intake."""
    from .kaggle_ltx25 import verify_return
    data = verify_return(bundle, run_directory, expected_code_sha)
    with tempfile.TemporaryDirectory(prefix="ltx25-return-") as tmp:
        source = Path(tmp)/"source.mp4"
        source.write_bytes(data)
        return import_result(direction, bundle, source, receipt)

def _result_for(direction, bundle, receipt):
    job = _job_for(direction, bundle)
    r = worker._json(Path(receipt))
    if (not isinstance(r, dict) or type(r.get("version")) is not int or r.get("version") != 1
            or r.get("provider") != PROVIDER
            or r.get("job_sha256") != job["job_sha256"]
            or r.get("scene_id") != job["scene_id"]
            or r.get("status") != "awaiting_visual_review"
            or r.get("approved") is not False
            or r.get("provider_identity_verified") is not False):
        raise ValueError("LTX result does not match current job and review state")
    grid = r.get("grid_artifact")
    if (not isinstance(grid, dict) or grid.get("method") != METHOD
            or grid.get("status") != "not_flagged"):
        raise ValueError("Re-import result with current grid inspection")
    ref = video_asset.validate_asset(r.get("video_asset"))
    if (ref["sha256"] != r.get("source_sha256") or ref["start_seconds"] != 0
            or ref["origin"] != "ai_generated"
            or r.get("binding") != {"scene_id":job["scene_id"],"video_asset":ref}):
        raise ValueError("Invalid source-bound LTX receipt")
    path = video_asset._root()/ref["file"]
    data = video_asset._read(path)
    with tempfile.TemporaryDirectory(prefix="ltx25-boundary-") as tmp:
        private = Path(tmp)/"source.mp4"
        private.write_bytes(data)
        tail = ltx._last_frame(private, ref["sha256"])
        # Sample the end of the 2s edit at 47/24 seconds. The extra
        # decoded frame conditions the next clip; do not loop it.
        first = _frame(private, 0, (320,192))
        outgoing = _frame(private, 47/24, (320,192))
    return job, ref, tail, first, outgoing


def chain_bindings(direction, pairs):
    """Validate a complete ordered chain, return draft bindings for existing compile.

    Every incoming anchor must be the exact decoded frame #48 of the staged
    preceding receipt, not merely a matching claimed SHA. Never approve or
    lock footage. Directors must still review both moving shots.
    """
    worker._local()
    d = prepare(direction)
    if not isinstance(pairs, list) or len(pairs) != len(d["scenes"]):
        raise ValueError("Supply exactly one ordered bundle/receipt pair per scene")
    bindings, boundaries, seen = [], [], set()
    previous = None
    for scene, pair in zip(d["scenes"], pairs):
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError("Expected bundle/receipt pair")
        job, ref, tail, head, outgoing = _result_for(d, *pair)
        if job["scene_id"] != scene["scene_id"] or ref["sha256"] in seen:
            raise ValueError("Incorrect narrative order or duplicate source clip")
        if previous is None:
            if job["predecessor"] is not None:
                raise ValueError("First scene cannot have a predecessor")
        else:
            prior_job, prior_ref, prior_tail, prior_outgoing = previous
            expected = {"job_sha256": prior_job["job_sha256"],
                        "video_sha256": prior_ref["sha256"], "frame_index": 48,
                        "review": "operator_attested_not_independently_verified"}
            anchor = Path(pair[0])/(job["anchor_sha256"]+".png")
            if job["predecessor"] != expected or visual_asset._read(anchor) != prior_tail:
                raise ValueError("Incoming anchor does not match the preceding staged clip")
            with Image.open(io.BytesIO(prior_tail)) as im:
                anchor_image = im.convert("RGB").resize((320,192), Image.Resampling.LANCZOS)
            boundaries.append({"from_scene":prior_job["scene_id"],"to_scene":job["scene_id"],
                               "anchor_sha256":job["anchor_sha256"],"exact_decoded_tail_match":True,
                               "anchor_to_head_rgb_mad":_difference(anchor_image, head),
                               "displayed_boundary_rgb_mad":_difference(prior_outgoing, head),
                               "semantic_continuity_verified":False})
        seen.add(ref["sha256"])
        bindings.append({"scene_id":job["scene_id"],"video_asset":ref})
        previous = job, ref, tail, outgoing
    return {"version":1,"direction_sha256":worker._digest(worker._canonical(d)),
            "status":"awaiting_visual_review","approved":False,
            "bindings":bindings,"boundaries":boundaries}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    i = sub.add_parser("import-result")
    for name in ("direction","bundle","source","receipt"):
        i.add_argument(name, type=Path)
    w = sub.add_parser("import-worker")
    for name in ("direction","bundle","run_directory","receipt"):
        w.add_argument(name,type=Path)
    w.add_argument("--expected-code-sha",required=True)
    c = sub.add_parser("chain")
    c.add_argument("direction", type=Path)
    c.add_argument("output", type=Path)
    c.add_argument("paths", nargs="+", type=Path, help="Ordered bundle receipt pairs")
    a = p.parse_args()
    d = worker._json(a.direction)
    if a.action == "import-result":
        result = import_result(d, a.bundle, a.source, a.receipt)
    elif a.action == "import-worker":
        result = import_worker_result(d,a.bundle,a.run_directory,a.expected_code_sha,a.receipt)
    else:
        if len(a.paths)%2:
            p.error("Provide bundle receipt pairs")
        result = chain_bindings(d, list(zip(a.paths[::2],a.paths[1::2])))
        worker._write(a.output, result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
