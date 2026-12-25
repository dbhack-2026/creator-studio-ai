"""Rendered narration-bound compositions and the legacy title-card call."""
import copy
import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import ImageStat

from creator_studio import engine, pacing_direction
from creator_studio.clips import _input
from creator_studio.production import produce_plan
from test_integrated_direction import FLAGS
from test_measured_visual_beats import speech_fixture, frame, mad


def scene(sid, narration, labels, asset):
    return {"scene_id":sid,"narration":narration,"subject":"system","action":"explains",
            "setting":"context","media_strategy":"adaptive","visual_goal":"show_action",
            "graphic":{"layout":"sequence","labels":labels,"placement":"standalone"},
            "narration_asset":asset}


class PacingTests(unittest.TestCase):
    def test_paced_clip_frames_and_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); wav=root/"voice.wav"
            speech_fixture("First heat water, then steam rises.",wav)
            asset={"file":wav.name,"sha256":hashlib.sha256(wav.read_bytes()).hexdigest()}
            with patch.dict(os.environ,{**FLAGS,"CREATOR_NARRATION_ROOT":str(root)}):
                scenes=[]
                for sid,left,right in (
                    ("water","A wide view shows pipes,","a close-up highlights valves."),
                    ("energy","Look closely at the battery,","remember the stored energy.")):
                    chunks=[{"text":left,"samples":72000},{"text":right,"samples":24000}]
                    scenes.append(scene(sid,left+" "+right,[left,right],{**asset,"chunks":chunks}))
                plain=engine.validate({"schema_version":1,"title":"Systems","format":"landscape",
                                      "tts":"kokoro","scenes":scenes})
                paced=engine.validate({**plain,"pacing_style":pacing_direction.EDITORIAL_BEATS})
                self.assertEqual(engine.validate(paced),paced)
                for bad in ("unknown",True,{}):
                    with self.assertRaises(ValueError):
                        engine.validate({**plain,"pacing_style":bad})
                with patch.dict(os.environ,{"CREATOR_CLOUD":"1"}):
                    with self.assertRaisesRegex(ValueError,"local-only"):
                        engine.validate(paced)
                for s in scenes:
                    self.assertNotEqual(_input(plain,s["scene_id"],360)[1],_input(paced,s["scene_id"],360)[1])
                strict=copy.deepcopy(plain)
                strict["scenes"][0].pop("visual_goal");strict["scenes"][0].pop("query")
                strict["scenes"][0]["media_strategy"]="original_graphic"
                self.assertEqual(_input(strict,"water",360)[1],_input({**strict,"pacing_style":pacing_direction.EDITORIAL_BEATS},"water",360)[1])
                ordinary=copy.deepcopy(plain)
                ordinary["scenes"][0]=scene("water","Water moves slowly, pressure increases.",
                                             ["Water moves slowly","pressure increases"],asset)
                self.assertEqual(_input(ordinary,"water",360)[1],_input({**ordinary,"pacing_style":pacing_direction.EDITORIAL_BEATS},"water",360)[1])
                with patch("creator_studio.engine.speak",side_effect=AssertionError("TTS must not run")):
                    base=produce_plan(plain,root/"work")
                    report=produce_plan(paced,root/"work")
                    self.assertEqual(report["status"],"preview_ready")
                    self.assertEqual(report["new_renders"],2)
                    self.assertEqual(produce_plan(paced,root/"work")["new_renders"],0)
                before=base["preview"];after=report["preview"]
                rows=after["pacing_review"]["scenes"]
                self.assertEqual([[b["layout"] for b in r["direction"]["beats"]] for r in rows],
                                 [["wide_context","detail_focus"],["detail_focus","takeaway"]])
                self.assertTrue(all(r["applied"] for r in rows))
                self.assertEqual([b["start_seconds"] for b in rows[0]["direction"]["beats"]],[0.,3.])
                self.assertEqual(after["caption_audit"]["status"],"measured")
                self.assertFalse(after["editorially_verified"])
                f1=root/"work"/base["preview_path"];f2=root/"work"/report["preview_path"]
                self.assertEqual((f1.parent/"captions.srt").read_bytes(),(f2.parent/"captions.srt").read_bytes())
                # Actual decoded geometry changes vs old centered text, yet
                # the new layouts settle on stable, readable holds.
                for at in (1.,3.65,5.2,7.75):
                    self.assertGreater(mad(frame(f1,at),frame(f2,at),(50,90,590,235)),3.)
                self.assertLess(mad(frame(f2,1.0),frame(f2,1.6),(0,0,640,230)),2.)
                # Panel luminance rises at the detail beat; not just metadata.
                def lum(im): return ImageStat.Stat(im.crop((70,108,115,205)).convert("L")).mean[0]
                self.assertGreater(lum(frame(f2,3.65)),lum(frame(f2,1.0))+5.)
                engine.run(["ffmpeg","-v","error","-xerror","-i",str(f2),"-f","null","-"])
                print("Paced preview:",after["quality"]["duration"],"seconds",flush=True)

    def test_conservative_pacing_and_legacy_title_card(self):
        self.assertIsNone(pacing_direction.plan("A wide view, a close-up.",["A wide view","a close-up"],[0.,3.6],4.,"estimated"))
        self.assertIsNone(pacing_direction.plan("Water flows. Pressure changes.",["Water flows","Pressure changes"],[0.,2.],4.,"estimated"))
        result=pacing_direction.plan("Why does water move?",["Why does","water move"],[0.,2.],4.,"estimated")
        self.assertEqual(result["beats"][0]["layout"],"question")
        # Reproduce exact old CI mock signature without pytest/model weights.
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,FLAGS), \
            patch.dict(sys.modules,{"kokoro":SimpleNamespace(KPipeline=lambda **kw:object())}), \
            patch.object(engine,"speak",return_value=None), patch.object(engine,"duration",return_value=1.), \
            patch.object(engine,"card",lambda *a:None), patch.object(engine,"run",return_value=""), \
            patch.object(engine,"inspect_export",return_value={"duration":2.}), \
            patch.object(engine,"master_export_audio",return_value={"after":{"passes":True}}):
            r=engine.render({"title":"Demo","tts":"kokoro","scenes":[{"narration":"One."},{"narration":"Two."}]},Path(tmp))
            self.assertEqual(r["narration_engine"],"kokoro")
