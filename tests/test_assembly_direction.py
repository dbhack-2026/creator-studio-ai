"""Decoded caption-safe chapter transitions over existing clip versions."""
import copy
import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import ImageStat

from creator_studio.assembly_direction import CHAPTER_DIP, _audio_hash, _audio_clock, plan_boundaries
from creator_studio.clips import _input, assemble_preview, assemble_approved, clip_status
from creator_studio.engine import run, validate
from creator_studio.planner import plan_script
from creator_studio.production import produce_plan
from test_integrated_direction import FLAGS
from test_measured_visual_beats import speech_fixture, frame


class AssemblyDirectionTests(unittest.TestCase):
    def test_real_transition_reuses_clips_without_audio_or_caption_changes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            wav = root/"fixture.wav"
            speech_fixture("First heat water, then steam rises.",wav)
            digest = hashlib.sha256(wav.read_bytes()).hexdigest()
            with patch.dict(os.environ,{**FLAGS,"CREATOR_NARRATION_ROOT":str(root)}):
                plan=plan_script("Water systems",
                    "Water flows through the pipe. Turning to pumps, pressure changes the flow. Next water reaches the tank.",
                    format="landscape")
                for scene in plan["scenes"]:
                    scene["narration_asset"]={"file":wav.name,"sha256":digest}
                styled=validate({**plan,"assembly_style":CHAPTER_DIP})
                self.assertEqual(validate(styled),styled)
                with self.assertRaises(ValueError):
                    validate({**plan,"assembly_style":"unrestricted"})
                with patch.dict(os.environ,{"CREATOR_CLOUD":"1"}):
                    with self.assertRaisesRegex(ValueError,"local-only"):
                        validate(styled)
                for scene in plan["scenes"]:
                    self.assertEqual(_input(plan,scene["scene_id"],360)[1],
                                     _input(styled,scene["scene_id"],360)[1])
                with patch("creator_studio.engine.speak",side_effect=AssertionError("TTS must not run")):
                    baseline=produce_plan(plan,root/"work")
                    # Reproduce the CI platform's one-frame discrepancy
                    # on *every* clip even if local FFmpeg has equal counts.
                    import json
                    from creator_studio.audio_mix import video_stream_timing
                    from creator_studio.clips import _version_dir
                    for sid,version in baseline["selected_versions"].items():
                        folder=_version_dir(root/"work",sid,version)
                        final_count=video_stream_timing(folder/"final.mp4")["frames"]
                        clean_count=video_stream_timing(folder/"clean.mp4")["frames"]
                        if clean_count!=final_count-1:
                            run(["ffmpeg","-v","error","-i",str(folder/"clean.mp4"),
                                 "-vf",f"trim=end_frame={final_count-1},setpts=N/(30*TB)",
                                 "-c:v","libx264","-threads","1","-an",str(folder/"fixture.mp4")])
                            (folder/"fixture.mp4").replace(folder/"clean.mp4")
                        record_file=folder/"clip.json"
                        record=json.loads(record_file.read_text())
                        record["clean_video_sha256"]=hashlib.sha256((folder/"clean.mp4").read_bytes()).hexdigest()
                        record_file.write_text(json.dumps(record))
                        self.assertEqual(video_stream_timing(folder/"clean.mp4")["frames"],final_count-1)
                    edited=produce_plan(styled,root/"work")
                self.assertEqual(baseline["new_renders"],3)
                self.assertEqual(edited["new_renders"],0)
                self.assertEqual(edited["selected_versions"],baseline["selected_versions"])
                before=baseline["preview"]; after=edited["preview"]
                self.assertEqual([c["clean_plate_frame_adjustment"] for c in after["clips"]],[1,1,1])
                self.assertEqual(after["transition_review"]["status"],"chapter_dips_rendered")
                review=after["transition_review"]
                self.assertEqual([r["method"] for r in review["boundaries"]],["dip","cut"])
                self.assertTrue(review["applied"])
                self.assertEqual(after["assembly"],"caption_safe_chapter_dips")
                self.assertFalse(after["editorially_verified"])
                self.assertEqual(after["caption_audit"]["status"],"measured")
                first=root/"work"/baseline["preview_path"]
                second=root/"work"/edited["preview_path"]
                self.assertEqual((first.parent/"captions.srt").read_bytes(),
                                 (second.parent/"captions.srt").read_bytes())
                self.assertEqual(_audio_hash(first,run),_audio_hash(second,run))
                self.assertEqual(_audio_clock(first,run),_audio_clock(second,run))
                self.assertAlmostEqual(before["quality"]["duration"],after["quality"]["duration"],delta=.04)
                cut=review["boundaries"][0]["at_seconds"]
                # Darkened outgoing and incoming clean frames, but the normal
                # image has returned away from the transition.
                def lum(image):
                    return ImageStat.Stat(image.crop((0,0,640,170)).convert("L")).mean[0]
                for at in (cut-.055,cut+.055):
                    self.assertLess(lum(frame(second,at)),lum(frame(first,at))*.85)
                for at in (1.0,cut+.7):
                    self.assertAlmostEqual(lum(frame(second,at)),lum(frame(first,at)),delta=6)
                self.assertFalse(list((root/"work").rglob("approval.json")))
                with self.assertRaisesRegex(ValueError,"preview-only"):
                    assemble_approved(styled,root/"work",edited["selected_versions"])
                # Legacy versions lacking clean plates remain reusable as
                # hard cuts; tampered declared plates are not silently used.
                from creator_studio.clips import _version_dir
                scene=plan["scenes"][0]["scene_id"]
                version=edited["selected_versions"][scene]
                folder=_version_dir(root/"work",scene,version)
                import json
                record_file=folder/"clip.json"
                original=record_file.read_bytes()
                legacy=json.loads(original)
                legacy.pop("clean_video_sha256")
                record_file.write_text(json.dumps(legacy))
                try:
                    fallback=assemble_preview(styled,root/"work",edited["selected_versions"])
                    self.assertEqual(fallback["transition_review"]["status"],"legacy_clean_plate_missing")
                    self.assertFalse(fallback["transition_review"]["applied"])
                finally:
                    record_file.write_bytes(original)
                (folder/"clean.mp4").write_bytes(b"tampered")
                self.assertFalse(clip_status(styled,root/"work")[scene][0]["matches_plan"])
                print("Transition preview:",after["quality"]["duration"],"seconds; 3 reused clips",flush=True)

    def test_boundary_budget_and_ordinary_process_cuts(self):
        scenes=[{"narration":"Water flows."}]+[{"narration":"Turning to another topic."} for _ in range(7)]
        records=[{"scene_id":str(i),"start_seconds":i*4.,"duration_seconds":4.} for i in range(8)]
        rows=plan_boundaries(scenes,records)
        self.assertEqual(sum(r["method"]=="dip" for r in rows),5)
        self.assertEqual(rows[-1]["reason"],"transition_budget")
        scenes[1]["narration"]="Then the machine rotates."
        records[2]["duration_seconds"]=1.
        rows=plan_boundaries(scenes,records)
        self.assertEqual(rows[0]["reason"],"continuity_cut")
        self.assertEqual(rows[1]["reason"],"clip_too_short")
