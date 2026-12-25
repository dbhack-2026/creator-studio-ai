"""Verify actual decoded visual consistency, not just plan metadata."""
import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import ImageStat

from creator_studio.clips import _input
from creator_studio.engine import validate, run
from creator_studio.planner import plan_script
from creator_studio.production import produce_plan
from creator_studio.quality import caption_filter
from creator_studio.visual_theme import THEMES
from test_integrated_direction import FLAGS
from test_measured_visual_beats import speech_fixture, frame


class VisualThemeTests(unittest.TestCase):
    def test_themed_mixed_graphics_and_cached_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            wav=root/"fixture.wav"
            speech_fixture("First heat water, then steam rises.",wav)
            digest=hashlib.sha256(wav.read_bytes()).hexdigest()
            with patch.dict(os.environ,{**FLAGS,"CREATOR_NARRATION_ROOT":str(root)}):
                plan=plan_script("Pump systems",
                    "Water moves through a pipe. When water flows in, the float rises. Pump A uses 20 watts, whereas Pump B uses 40 watts.",
                    tts="kokoro",format="landscape",direction_profile="integrated_v1")
                for s in plan["scenes"]:
                    s["narration_asset"]={"file":wav.name,"sha256":digest}
                styled=validate({**plan,"visual_theme":"graphite_amber"})
                self.assertEqual(validate(styled),styled)
                self.assertNotEqual(caption_filter(False,theme="graphite_amber"),caption_filter(False,theme="midnight_teal"))
                for bad in ("arbitrary",{"base":"red"},True):
                    with self.assertRaises(ValueError):
                        validate({**plan,"visual_theme":bad})
                with patch.dict(os.environ,{"CREATOR_CLOUD":"1"}):
                    with self.assertRaisesRegex(ValueError,"local-only"):
                        validate(styled)
                for s in plan["scenes"]:
                    self.assertNotEqual(_input(plan,s["scene_id"],360)[1],_input(styled,s["scene_id"],360)[1])
                with patch("creator_studio.engine.speak",side_effect=AssertionError("TTS must not run")):
                    report=produce_plan(styled,root/"work")
                    self.assertEqual(report["status"],"preview_ready")
                    self.assertEqual(report["new_renders"],3)
                    again=produce_plan(styled,root/"work")
                    self.assertEqual(again["new_renders"],0)
                preview=report["preview"]
                self.assertEqual(preview["caption_audit"]["status"],"measured")
                self.assertFalse(preview["editorially_verified"])
                self.assertEqual([c["visual_source"]["composition_method"] for c in preview["clips"]],
                                 ["kinetic_narration","animated_conditional_rise","animated_quantitative_comparison"])
                for row in preview["visual_theme_review"]["scenes"]:
                    self.assertEqual(row["id"],"graphite_amber")
                    self.assertTrue(row["caption_style_applied"])
                    self.assertTrue(row["generated_graphics_applied"])
                    self.assertFalse(row["media_recolored"])
                out=root/"work"/report["preview_path"]
                run(["ffmpeg","-v","error","-xerror","-i",str(out),"-f","null","-"])
                # Background corner remains the same intended warm graphite
                # across three distinct rendering implementations.
                expected=THEMES["graphite_amber"]["base"]
                for c in preview["clips"]:
                    rgb=ImageStat.Stat(frame(out,c["start_seconds"]+1.0).crop((2,2,15,15))).mean
                    self.assertTrue(all(abs(a-b)<12 for a,b in zip(rgb,expected)),rgb)
                    self.assertGreater(rgb[0],rgb[2])
                print("Themed three-scene preview:",preview["quality"]["duration"],flush=True)
