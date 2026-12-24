"""Real decoded two-composition clips, using synthetic verified-source fixtures."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from creator_studio.clips import assemble_preview, render_clip
from creator_studio.detail_cut import cut_plan
from creator_studio.engine import run


def speech(text,path,*args,**kwargs):
    run(["ffmpeg","-v","error","-y","-f","lavfi","-i","sine=frequency=650:duration=7",
         "-ar","24000",str(path)])
    left,right=text.split(", ",1)
    return [(left+",",3.5),(right,3.5)]


def marker_width(path,at):
    raw=subprocess.run(["ffmpeg","-v","error","-ss",str(at),"-i",str(path),"-frames:v","1",
                        "-f","rawvideo","-pix_fmt","rgb24","-"],capture_output=True,check=True,timeout=20).stdout
    image=Image.frombytes("RGB",(640,360),raw)
    def red(x):
        r,g,b=image.getpixel((x,150))
        return r>180 and g<70 and b<70
    self_center=320
    assert red(self_center)
    left=right=self_center
    while left>0 and red(left-1):left-=1
    while right<639 and red(right+1):right+=1
    return right-left+1


def audio_hash(path):
    return run(["ffmpeg","-v","error","-i",str(path),"-map","0:a:0","-c:a","pcm_s16le","-f","hash","-hash","sha256","-"]).strip()


def project(topic):
    return {"schema_version":1,"title":topic,"format":"landscape","stock":True,"scenes":[{
        "scene_id":"shot","subject":topic,"action":"inspect","setting":"context",
        "narration":f"A wide view shows the {topic}, a close-up highlights the detail.",
        "media_strategy":"adaptive","visual_goal":"show_action",
        "graphic":{"layout":"sequence","labels":[f"shows the {topic}","highlights the detail"]}}]}


class DetailCutTests(unittest.TestCase):
    def test_conservative_measured_intent(self):
        chunks=[("A wide view shows the rotor,",3.5),("a close-up shows detail.",3.5)]
        text=" ".join(c[0] for c in chunks)
        self.assertEqual(cut_plan(text,chunks,7.)["cut_seconds"],3.5)
        self.assertIsNone(cut_plan(text,[],7.))
        self.assertIsNone(cut_plan(text,chunks,8.))
        self.assertIsNone(cut_plan(text,[(chunks[0][0],1.),(chunks[1][0],6.)],7.))
        neg=[(chunks[0][0],3.5),("not a close-up.",3.5)]
        self.assertIsNone(cut_plan(" ".join(c[0] for c in neg),neg,7.))

    def test_actual_before_after_and_semantic_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            assets=root/"assets";assets.mkdir()
            # Moving background, fixed central optical test marker.
            run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=s=1280x720:r=30",
                 "-vf","drawbox=x=440:y=180:w=400:h=220:color=red:t=fill",
                 "-t","8","-c:v","libx264","-threads","1",str(assets/"fixture.mp4")])
            env={"CREATOR_CLOUD":"0","CREATOR_LOCAL_MEDIA":str(assets),"CREATOR_STUDIO_MEDIA":"",
                 "CREATOR_COMMONS":"0","CREATOR_ARCHIVE":"0","CREATOR_OPENVERSE":"0",
                 "CREATOR_SEMANTIC_MODEL":"fixture","CREATOR_LOCAL_MUSIC":"","CREATOR_MOTION_SELECTION":"0",
                 "CREATOR_WEB_HANDOFF":""}
            with patch.dict(os.environ,env),patch("creator_studio.engine.speak",speech), \
                 patch("creator_studio.engine.SemanticVerifier"), \
                 patch("creator_studio.engine.search_stock",return_value=[]), \
                 patch("creator_studio.engine.pexels.discover",return_value=[]):
                for topic in ("rotor","glacier"):
                    with self.subTest(topic=topic):
                        (assets/"manifest.json").write_text(json.dumps([{
                            "file":"fixture.mp4","source":f"fixture:{topic}","photographer":"synthetic test fixture",
                            "license":"CC0","tags":f"{topic} inspect context"}]))
                        spec=project(topic)
                        work=root/topic
                        outputs=[]
                        for mode in (("baseline","accepted","rejected","encode_failure") if topic=="rotor" else ("baseline","accepted","rejected")):
                            calls=[]
                            def score(frames,query,narration,verifier):
                                calls.append((len(frames),narration,frames[0].size))
                                return {"accepted":not (mode=="rejected" and "wide view" not in narration)}
                            with patch("creator_studio.engine.assess_editorial_clip",side_effect=score):
                                if mode=="baseline":
                                    with patch("creator_studio.detail_cut.cut_plan",return_value=None):
                                        rec=render_clip(spec,work,"shot")
                                elif mode=="encode_failure":
                                    def fail_cut(args,*a,**kw):
                                        if any("split[wide]" in str(arg) for arg in args):
                                            raise RuntimeError("fixture encode failure")
                                        return run(args,*a,**kw)
                                    with patch("creator_studio.engine.run",side_effect=fail_cut):
                                        rec=render_clip(spec,work,"shot")
                                else:
                                    rec=render_clip(spec,work,"shot")
                            src=rec["visual_source"]
                            self.assertEqual(src["kind"],"stock_footage")
                            self.assertTrue(src["semantic_evidence"]["accepted"])
                            self.assertEqual(len(rec["credits"]),1)
                            self.assertEqual(len(calls),1 if mode=="baseline" else 2)
                            if mode!="baseline":
                                self.assertEqual(src["internal_edit"]["applied"],mode=="accepted")
                                self.assertEqual(calls[1][0],3)
                                self.assertLess(calls[1][2][0],calls[0][2][0])
                            if mode=="encode_failure":
                                self.assertEqual(src["internal_edit"]["reason"],"detail_encode_failed")
                            if mode=="accepted":
                                self.assertEqual(src["authored_cut_seconds"],3.5)
                                self.assertGreater(rec["evaluation"]["measurements"]["motion"]["authored_cut_guard_pairs"],0)
                            else:
                                self.assertNotIn("authored_cut_seconds",src)
                            r=assemble_preview(spec,work,{"shot":rec["version"]})
                            self.assertFalse(r["editorially_verified"])
                            self.assertEqual(r["caption_audit"]["status"],"measured")
                            if mode=="accepted":
                                self.assertGreater(r["motion_review"]["shots"][0]["authored_cut_guard_pairs"],0)
                            path=work/"previews"/r["export_id"]/r["video"]
                            run(["ffmpeg","-v","error","-xerror","-i",str(path),"-f","null","-"])
                            outputs.append((path,r))
                        base,after,rejected=outputs[:3]
                        widths=[(marker_width(p,2.5),marker_width(p,4.5)) for p,_ in outputs]
                        print(topic,"decoded marker width",widths,flush=True)
                        self.assertLessEqual(abs(widths[0][0]-widths[0][1]),3)
                        self.assertLessEqual(abs(widths[1][0]-widths[0][0]),3)
                        self.assertGreater(widths[1][1]-widths[1][0],35)
                        self.assertLessEqual(abs(widths[2][1]-widths[0][1]),3)
                        if len(widths)>3:
                            self.assertEqual(widths[3],widths[0])
                        for path,r in outputs[1:]:
                            self.assertEqual(audio_hash(path),audio_hash(base[0]))
                            self.assertEqual(path.with_name("captions.srt").read_bytes(),base[0].with_name("captions.srt").read_bytes())
                            self.assertAlmostEqual(r["quality"]["duration"],base[1]["quality"]["duration"],delta=.05)
