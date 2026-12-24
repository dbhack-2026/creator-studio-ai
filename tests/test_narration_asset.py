"""Exercise the actual local recorded-narration path without paid speech services."""
import copy
import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from creator_studio.clips import _input
from creator_studio.engine import render, run, validate
from creator_studio.narration_asset import load, validate_asset
from creator_studio.planner import plan_script
from creator_studio.production import produce_plan
from test_integrated_direction import FLAGS
from test_measured_visual_beats import speech_fixture


class NarrationAssetTests(unittest.TestCase):
    def test_validation_and_actual_clip_assembly(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "voice.wav"
            speech_fixture("First heat water, then steam rises.", source)
            original = source.read_bytes()
            digest = hashlib.sha256(original).hexdigest()
            with patch.dict(os.environ, {**FLAGS, "CREATOR_NARRATION_ROOT": str(root)}):
                plan = plan_script("Pump systems",
                    "When water flows in, the float rises. Pump A uses 20 watts, whereas Pump B uses 40 watts.",
                    tts="kokoro", format="landscape", direction_profile="integrated_v1")
                for scene in plan["scenes"]:
                    left, right = scene["narration"].split(", ", 1)
                    scene["narration_asset"] = {"file": source.name, "sha256": digest,
                        "chunks": [{"text": left + ",", "samples": 72000},
                                   {"text": right, "samples": 24000}]}
                self.assertEqual(validate(plan), plan)
                asset = plan["scenes"][0]["narration_asset"]
                narration = plan["scenes"][0]["narration"]
                for bad in ({**asset, "file": "../voice.wav"}, {**asset, "file": "https://voice.wav"},
                            {**asset, "sha256": "A"*64}, {**asset, "chunks": [{"text":"bad","samples": 96000}]}):
                    with self.assertRaises(ValueError):
                        validate_asset(bad, narration)
                for bad in ({**asset, "file": "absent.wav"}, {**asset, "sha256": "0"*64}):
                    with self.assertRaises(ValueError):
                        load(bad, narration, root/"rejected.wav")
                miscount = copy.deepcopy(asset)
                miscount["chunks"][0]["samples"] -= 1
                with self.assertRaisesRegex(ValueError, "sample counts"):
                    load(miscount, narration, root/"rejected.wav")
                self.assertFalse((root/"rejected.wav").exists())
                (root/"link.wav").symlink_to(source)
                with self.assertRaises(ValueError):
                    load({**asset,"file":"link.wav"}, narration, root/"rejected.wav")
                timings, evidence = load({k:v for k,v in asset.items() if k!="chunks"},
                                         narration, root/"snapshot.wav")
                self.assertEqual(timings, [])
                self.assertEqual(evidence["timing_origin"], "estimated_within_recording")
                self.assertEqual((root/"snapshot.wav").read_bytes(), original)
                with patch.dict(os.environ, {"CREATOR_CLOUD": "1"}):
                    with self.assertRaisesRegex(ValueError,"local-only"):
                        validate(plan)
                changed = copy.deepcopy(plan)
                changed["scenes"][0]["narration_asset"]["sha256"] = "0"*64
                ids = [s["scene_id"] for s in plan["scenes"]]
                self.assertNotEqual(_input(plan,ids[0],360)[1], _input(changed,ids[0],360)[1])
                self.assertEqual(_input(plan,ids[1],360)[1], _input(changed,ids[1],360)[1])
                with patch("creator_studio.engine.speak", side_effect=AssertionError("TTS must not run")):
                    report = produce_plan(plan, root/"work")
                    self.assertEqual(report["status"], "preview_ready")
                    self.assertEqual(report["new_renders"], 2)
                    preview = report["preview"]
                    self.assertEqual(preview["caption_audit"]["status"], "measured")
                    for clip in preview["clips"]:
                        ev = clip["visual_source"]["narration_asset_evidence"]
                        self.assertEqual(ev["sha256"], digest)
                        self.assertEqual(ev["sample_frames"], 96000)
                        self.assertEqual(ev["timing_origin"], "operator_supplied_sample_map")
                        self.assertFalse(ev["spoken_text_verified"])
                        self.assertFalse(ev["word_alignment_verified"])
                        self.assertEqual(clip["visual_source"]["narration_engine"], "recorded")
                    a,b = [c["visual_source"] for c in preview["clips"]]
                    self.assertEqual(a["causal_direction"]["timing"]["starts_seconds"], [0.,3.])
                    self.assertEqual(b["quantitative_direction"]["timing"]["starts_seconds"], [0.,3.])
                    self.assertEqual([s["speech_timing"] for s in report["direction_review"]["scenes"]],
                                     ["operator_supplied_sample_map"]*2)
                    self.assertFalse(preview["editorially_verified"])
                    run(["ffmpeg","-v","error","-xerror","-i",str(root/"work"/report["preview_path"]),"-f","null","-"])
                    self.assertEqual(produce_plan(plan, root/"work")["new_renders"],0)
                    self.assertEqual(source.read_bytes(), original)
                    print("Recorded fixture: 2 clips, duration", preview["quality"]["duration"], flush=True)

                # Exercise legacy TTS routing alongside recorded audio in a
                # direct multi-scene render, using the same technical fixture.
                mixed = copy.deepcopy(plan)
                mixed["tts"] = "espeak"
                mixed["scenes"][1].pop("narration_asset")
                mixed.pop("direction_profile")
                def speech(text, path, *args, **kwargs):
                    path.write_bytes(original)
                    return []
                with patch("creator_studio.engine.speak", side_effect=speech) as synth:
                    result = render(mixed, root/"mixed", 360)
                self.assertEqual(synth.call_count, 1)
                self.assertEqual(result["narration_engine"], "mixed")
                self.assertEqual(result["caption_operator_timed_scenes"], 1)
                self.assertIn("recorded_voice_unreviewed", result["quality_review"]["blockers"])
                self.assertIn("synthetic_preview_voice", result["quality_review"]["blockers"])
                self.assertEqual([s["narration_engine"] for s in result["visual_sources"]], ["recorded", "espeak"])
