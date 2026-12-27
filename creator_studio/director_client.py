"""Local director handoff: materialize scoped actual video review evidence."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
from . import orchestrator

def write_review(project_id, directory, scene_id=None):
    """Write a safe local review bundle; no model is invoked or file uploaded."""
    directory=Path(directory)
    if directory.exists():
        raise ValueError("Review destination must be a new directory")
    packet=orchestrator.review_request(project_id,scene_id)
    data=base64.b64decode(packet.pop("review_mp4_base64"),validate=True)
    if len(data)>orchestrator.MAX_REVIEW_BYTES or hashlib.sha256(data).hexdigest()!=packet["proxy_sha256"]:
        raise ValueError("Review bundle integrity mismatch")
    directory.mkdir(mode=0o700,parents=False,exist_ok=False)
    try:
        (directory/"review.mp4").write_bytes(data)
        (directory/"review.json").write_text(json.dumps(packet,indent=2),encoding="utf-8")
    except BaseException:
        for filename in ("review.mp4","review.json"):
            (directory/filename).unlink(missing_ok=True)
        directory.rmdir()
        raise
    return packet

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_id")
    parser.add_argument("output_directory",type=Path)
    parser.add_argument("--scene-id")
    args=parser.parse_args()
    packet=write_review(args.project_id,args.output_directory,args.scene_id)
    print(json.dumps({"project_id":packet["project_id"],"scene_id":packet["scene_id"],
                      "proxy_sha256":packet["proxy_sha256"],"directory":str(args.output_directory)}))

if __name__=="__main__":main()
