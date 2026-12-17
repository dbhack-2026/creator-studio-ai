"""Independent exported-video evidence of authored cut and cut-safe motion."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import ImageChops,ImageStat
from creator_studio.engine import render,validate
from creator_studio.hybrid import validate_explainer,cut_frame
from creator_studio.frame_motion import sample_shot
from test_spatial_environments import frame
from test_mixed_studio import tone

CASES=(("technology","glasses","map","fit"),
       ("science","volcano","lava","observe"),
       ("travel","map","train","consult"))

def difference(a,b):
    box=(0,round(a.height*.22),a.width,round(a.height*.72))
    return sum(ImageStat.Stat(ImageChops.difference(a.crop(box),b.crop(box))).mean)/3

class HybridCoverageTests(unittest.TestCase):
    def test_contract(self):
        base={"intent":"interaction","subject":"glasses","target":"map","action":"fit","coverage":"detail_cut"}
        self.assertEqual(validate_explainer(base),base)
        self.assertEqual(cut_frame(base,4.5),76)
        for extra in ({"coverage":"unknown"},{"coverage":[]},{"action":"inspect"},{"target":"phone"}):
            with self.assertRaises(ValueError):validate_explainer({**base,**extra})
        with self.assertRaises(ValueError):cut_frame(base,1.5)
        with self.assertRaises(ValueError):
            validate({"title":"Test","scenes":[{"narration":"test","query":"glasses","explainer":base,"studio_alternative":True}]})

    def test_matched_engine_exports(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            env={"CREATOR_CLOUD":"0","CREATOR_COMPACT":"0","CREATOR_HYBRID_EXPLAINER":"1",
                 "CREATOR_STUDIO_MEDIA":"","CREATOR_LOCAL_MUSIC":"","CREATOR_SEMANTIC_MODEL":"",
                 "CREATOR_WEB_HANDOFF":"","CREATOR_CONTINUOUS_ORIGINAL_MOTION":"0"}
            with patch.dict(os.environ,env),patch("creator_studio.engine.speak",tone),patch("creator_studio.engine.search_stock",side_effect=AssertionError("network prohibited")):
                for topic,subject,target,action in CASES:
                    with self.subTest(topic=topic):
                        plan={"intent":"interaction","subject":subject,"target":target,"action":action}
                        baseline={"title":topic,"stock":False,"scenes":[{"heading":topic,"narration":"Here is a view of "+topic+".","explainer":plan}]}
                        after={**baseline,"scenes":[{**baseline["scenes"][0],"explainer":{**plan,"coverage":"detail_cut"}}]}
                        a=render(baseline,root/(topic+"-old"),360)
                        b=render(after,root/(topic+"-new"),360)
                        av=root/(topic+"-old")/"final.mp4";bv=root/(topic+"-new")/"final.mp4"
                        cut=b["visual_sources"][0]["authored_cut_seconds"]
                        self.assertAlmostEqual(a["duration"],b["duration"],delta=.05)
                        self.assertEqual(a["hybrid_review"]["native_generated_frames"],b["hybrid_review"]["native_generated_frames"])
                        self.assertEqual(a["caption_measured_scenes"],b["caption_measured_scenes"])
                        old_diff=difference(frame(av,cut-.12),frame(av,cut+.12))
                        new_diff=difference(frame(bv,cut-.12),frame(bv,cut+.12))
                        self.assertGreater(new_diff,20)
                        self.assertGreater(new_diff,old_diff+12)
                        row=b["frame_motion_review"]["shots"][0]
                        self.assertGreater(row["authored_cut_guard_pairs"],0)
                        self.assertFalse(b["hybrid_review"]["semantic_verified"])
                        for v in (av,bv):
                            subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(v),"-f","null","-"],check=True,timeout=30)
                        print(topic,"cut MAD old/new",round(old_diff,2),round(new_diff,2),
                              "motion",a["hybrid_review"]["explainer_candidate_seconds"],b["hybrid_review"]["explainer_candidate_seconds"],
                              "guard",row["authored_cut_guard_pairs"],"duration",b["duration"],flush=True)

    def test_static_cut_not_motion(self):
        with tempfile.TemporaryDirectory() as temp:
            v=Path(temp)/"cut.mp4"
            subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=c=red:s=360x640:r=30:d=2",
               "-f","lavfi","-i","color=c=blue:s=360x640:r=30:d=2","-filter_complex","[0:v][1:v]concat=n=2:v=1:a=0",
               "-c:v","libx264","-threads","2",str(v)],check=True)
            evidence=sample_shot(v,0,4,authored_cut_seconds=2)
            self.assertEqual(evidence["status"],"sampled")
            self.assertGreater(evidence["authored_cut_guard_pairs"],0)
            self.assertEqual(evidence["candidate_seconds"],0)
            self.assertEqual(sample_shot(v,0,4,authored_cut_seconds=4)["status"],"invalid_authored_cut")
