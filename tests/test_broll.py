"""Actual B-roll edits across topics, with independent source admission."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from creator_studio.clips import assemble_preview, render_clip
from creator_studio.engine import run
from creator_studio.production import _asset_ids
from test_detail_cut import speech, project, audio_hash
from PIL import Image


def pixel(path,at):
    out=path.parent/"probe.png"
    run(["ffmpeg","-y","-v","error","-ss",str(at),"-i",str(path),"-frames:v","1",
         "-threads","1",str(out)])
    with Image.open(out) as im:
        val=im.convert("RGB").getpixel((320,150))
    out.unlink()
    return val


class BrollTests(unittest.TestCase):
    def test_two_topic_actual_broll_and_rejection(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); assets=root/"assets";assets.mkdir()
            for name,color,seconds in (("primary","red",8),("detail","blue",4)):
                run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=s=1280x720:r=30",
                     "-vf",f"drawbox=x=440:y=180:w=400:h=220:color={color}:t=fill",
                     "-t",str(seconds),"-c:v","libx264","-threads","1",str(assets/f"{name}.mp4")])
            shutil.copyfile(assets/"primary.mp4",assets/"alias.mp4")
            env={"CREATOR_CLOUD":"0","CREATOR_LOCAL_MEDIA":str(assets),"CREATOR_STUDIO_MEDIA":"",
                 "CREATOR_COMMONS":"0","CREATOR_ARCHIVE":"0","CREATOR_OPENVERSE":"0",
                 "CREATOR_SEMANTIC_MODEL":"fixture","CREATOR_LOCAL_MUSIC":"","CREATOR_MOTION_SELECTION":"0",
                 "CREATOR_WEB_HANDOFF":"","CREATOR_LOCAL_BROLL":"1"}
            with patch.dict(os.environ,env),patch("creator_studio.engine.speak",speech), \
                 patch("creator_studio.engine.SemanticVerifier"), \
                 patch("creator_studio.engine.search_stock",return_value=[]), \
                 patch("creator_studio.engine.pexels.discover",return_value=[]):
                for topic in ("rotor","glacier"):
                    with self.subTest(topic=topic):
                        common={"license":"CC0","photographer":"synthetic test fixture"}
                        (assets/"manifest.json").write_text(json.dumps([
                           {**common,"file":"primary.mp4","source":"fixture:primary","tags":f"{topic} inspect context","duration":8},
                           {**common,"file":"alias.mp4","source":"fixture:alias","tags":f"{topic} close-up highlights the detail extra","duration":8},
                           {**common,"file":"detail.mp4","source":"fixture:detail","tags":f"{topic} close-up detail","duration":4}]))
                        spec=project(topic);work=root/topic
                        outputs=[]
                        for mode in (("baseline","accepted","rejected","reserved","encode_failure") if topic=="rotor" else ("baseline","accepted","rejected","reserved")):
                            calls=[]
                            def score(frames,query,narration,verifier):
                                calls.append((narration,frames[0].size))
                                # Reject all detail-phase verification to
                                # force the original wide shot in this branch.
                                return {"accepted":mode!="rejected" or "wide view" in narration}
                            with patch("creator_studio.engine.assess_editorial_clip",side_effect=score), \
                                 patch.dict(os.environ,{"CREATOR_LOCAL_BROLL":"0" if mode=="baseline" else "1"}):
                                if mode=="encode_failure":
                                    def fail_broll(args,*a,**kw):
                                        if any("[1:v]fps=30,trim" in str(arg) for arg in args):
                                            raise RuntimeError("fixture B-roll encoding failure")
                                        return run(args,*a,**kw)
                                    with patch("creator_studio.engine.run",side_effect=fail_broll):
                                        rec=render_clip(spec,work,"shot")
                                else:
                                    rec=render_clip(spec,work,"shot",exclude_assets=("fixture:detail",) if mode=="reserved" else ())
                            src=rec["visual_source"]
                            self.assertEqual(src["asset_identity"],"fixture:primary")
                            self.assertEqual(len(rec["credits"]),2 if mode=="accepted" else 1)
                            if mode=="accepted":
                                self.assertEqual(src["composition_method"],"verified_broll_cut")
                                self.assertEqual(src["secondary_asset_identity"],"fixture:detail")
                                self.assertEqual(src["internal_edit"]["source_count"],2)
                                self.assertEqual(src["internal_edit"]["secondary_asset"]["attempts"],2)
                                self.assertEqual(src["internal_edit"]["secondary_asset"]["asset_sha256"],
                                                 hashlib.sha256((assets/"detail.mp4").read_bytes()).hexdigest())
                                self.assertEqual(_asset_ids(rec),{"fixture:primary","fixture:detail"})
                                self.assertEqual(src["internal_edit"]["video_timing"]["frames"],210)
                            else:
                                self.assertNotIn("secondary_asset_identity",src)
                            if mode=="encode_failure":
                                self.assertEqual(src["internal_edit"]["reason"],"broll_encode_failed")
                                self.assertEqual(src["internal_edit"]["source_count"],1)
                                self.assertFalse(src["internal_edit"]["applied"])
                            out=assemble_preview(spec,work,{"shot":rec["version"]})
                            self.assertFalse(out["editorially_verified"])
                            path=work/"previews"/out["export_id"]/out["video"]
                            run(["ffmpeg","-v","error","-xerror","-i",str(path),"-f","null","-"])
                            outputs.append(path)
                            first,last=pixel(path,2.5),pixel(path,4.5)
                            print(topic,mode,"decoded center RGB",first,last,flush=True)
                            self.assertGreater(first[0],180)
                            if mode=="accepted":
                                self.assertGreater(last[2],180)
                                self.assertLess(last[0],70)
                            else:
                                self.assertGreater(last[0],180)
                        for path in outputs[1:]:
                            self.assertEqual(audio_hash(path),audio_hash(outputs[0]))
                            self.assertEqual(path.with_name("captions.srt").read_bytes(),
                                             outputs[0].with_name("captions.srt").read_bytes())
                        self.assertFalse(list(work.rglob("broll-*.mp4")))

    def test_secondary_source_reservations_in_clip_selection(self):
        from creator_studio.production import _diversify
        def row(version, primary, secondary):
            return {"version":version,"matches_plan":True,"media_request_fulfilled":True,
                    "visual_source":{"asset_identity":primary,"secondary_asset_identity":secondary,
                                     "kind":"stock_footage","semantic_evidence":{"accepted":True}}}
        current=row("a","primary-a","repeated")
        report={"selected_version":"a","approved":True,"new_renders":0,"reviews":[]}
        with patch("creator_studio.production._checked",return_value=(None,current)):
            preserved=_diversify({},Path("."),"shot",report,{"repeated"},360)
            self.assertEqual(preserved["asset_continuity"],"approved_repeat_preserved")
            with patch("creator_studio.production.clip_status",return_value={"shot":[
                     row("b","primary-b","repeated"),row("c","primary-c","distinct")]}), \
                 patch("creator_studio.production.evaluate_clip",return_value={"status":"review_required"}) as evaluate:
                selected=_diversify({},Path("."),"shot",{**report,"approved":False},{"repeated"},360)
                self.assertEqual(selected["selected_version"],"c")
                evaluate.assert_called_once()
