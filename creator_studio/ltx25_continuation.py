"""Reuse an approved initial native shot when extending a one-scene LTX story.

CPU-only. Preserve the original graph and anchor; rebind only the direction
identity, then condition the next beat on the exact reviewed final frame.
No render, provider attestation, publication or media upload.
"""
import argparse
import json
import shutil
from pathlib import Path

from . import generative_shot as worker, ltx25_story as ltx, video_asset, visual_asset
from .scene_direction import prepare


def extend_initial(original_direction, original_bundle, extended_direction,
                   reviewed_video, reviewed_sha256, destination, *, next_seed=43):
    worker._local()
    old, new = prepare(original_direction), prepare(extended_direction)
    # Deliberately limited to the initial shot: rebinding an already rendered
    # multi-shot chain would require new receipts for every predecessor link.
    if (len(old["scenes"]) != 1 or len(new["scenes"]) < 2
            or any(new[k] != old[k] for k in ("version","title","format","style"))
            or new["scenes"][:1] != old["scenes"]):
        raise ValueError("Extend the original single-scene direction without changing its first beat or style")
    for scene in new["scenes"]:
        ltx._scene(new, scene["scene_id"])
    base = Path(original_bundle)
    original = ltx.load_bundle(base)
    if (original["scene_id"] != old["scenes"][0]["scene_id"]
            or original["direction_sha256"] != worker._digest(worker._canonical(old))
            or original["predecessor"] is not None):
        raise ValueError("Original bundle must be the first job of the original direction")
    if not isinstance(reviewed_sha256, str) or not worker.HEX.fullmatch(reviewed_sha256):
        raise ValueError("Explicit reviewed source SHA-256 required")
    source = Path(reviewed_video)
    if worker._digest(video_asset._read(source)) != reviewed_sha256:
        raise ValueError("Reviewed source SHA-256 mismatch")

    dst = Path(destination)
    dst.mkdir(mode=0o700, exist_ok=False)
    try:
        first = dst/"shot-1"
        first.mkdir(mode=0o700)
        name = original["anchor_sha256"]+".png"
        anchor = visual_asset._read(base/name)
        if worker._digest(anchor) != original["anchor_sha256"]:
            raise ValueError("Original anchor changed")
        (first/name).write_bytes(anchor)
        graph = worker._json(base/"graph.json")
        worker._write(first/"graph.json", graph)
        rebound = {**original, "direction_sha256":worker._digest(worker._canonical(new))}
        del rebound["job_sha256"]
        rebound["job_sha256"] = worker._digest(worker._canonical(rebound))
        worker._write(first/"job.json", rebound)
        ltx.load_bundle(first)
        second = ltx.package(new,new["scenes"][1]["scene_id"],dst/"shot-2",
                             predecessor=first,reviewed_video=source,
                             reviewed_sha256=reviewed_sha256,seed=next_seed)
        worker._write(dst/"direction.json",new)
        receipt = {
            "version":1,"status":"next_shot_awaiting_render_and_visual_review",
            "original_job_sha256":original["job_sha256"],
            "original_direction_sha256":original["direction_sha256"],
            "extended_direction_sha256":rebound["direction_sha256"],
            "rebound_job_sha256":rebound["job_sha256"],
            "reviewed_source_sha256":reviewed_sha256,
            "source_review":"operator_attested_not_independently_verified",
            "first_graph_sha256":worker._digest(worker._canonical(graph)),
            "next_job_sha256":second["job_sha256"],
            "next_anchor_sha256":second["anchor_sha256"],
            "next_scene_id":second["scene_id"],
            "next_seed":second["seed"],
            "source_frame_index":48,
            "first_render_required":False,
            "provider_identity_verified":False,
            "approved":False,
            "remaining_render_count":len(new["scenes"])-1,
        }
        worker._write(dst/"continuation.json",receipt)
        return receipt
    except BaseException:
        shutil.rmtree(dst)
        raise


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("original_direction","original_bundle","extended_direction","reviewed_video","destination"):
        p.add_argument(name,type=Path)
    p.add_argument("--reviewed-sha256",required=True)
    p.add_argument("--next-seed",type=int,default=43)
    a=p.parse_args()
    print(json.dumps(extend_initial(worker._json(a.original_direction),a.original_bundle,
                                    worker._json(a.extended_direction),a.reviewed_video,
                                    a.reviewed_sha256,a.destination,next_seed=a.next_seed),indent=2))


if __name__=="__main__":
    main()
