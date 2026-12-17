"""Actual encoded matched hybrid edit controls; synthetic source and speech."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from creator_studio.engine import render, validate
from test_mixed_studio import TOPICS, source_clip, tone


class HybridAlternativeTests(unittest.TestCase):
    def test_validation(self):
        scene={"narration":"test","query":"battery","studio_alternative":True,
               "explainer":{"intent":"interaction","subject":"battery","target":"bulb"}}
        self.assertTrue(validate({"title":"Test","scenes":[scene]})["scenes"][0]["studio_alternative"])
        for changes in ({"studio_alternative":False},{"query":""},{"explainer":None},
                        {"studio_motion":True},{"source_url":"https://example.com"}):
            with self.assertRaises(ValueError):
                validate({"title":"Test","scenes":[{**scene,**changes}]})

    def test_encoded_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for idx,(topic,subject,target) in enumerate(TOPICS):
                with self.subTest(topic=topic):
                    media=root/f"media-{idx}";media.mkdir()
                    clip,item=source_clip(media,topic,idx)
                    # A short moving interval followed by a long frozen hold;
                    # the source passes old nonzero preflight, yet is weak.
                    weak=media/"weak.mp4"
                    subprocess.run(["ffmpeg","-v","error","-y","-i",str(clip),"-vf",
                                    "trim=duration=1.5,setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration=3", "-c:v","libx264","-threads","2",str(weak)],check=True)
                    (media/"manifest.json").write_text(json.dumps([{**item,"file":weak.name}]))
                    base={"title":topic,"stock":False,"scenes":[{"heading":topic,"narration":"Here is a view of "+topic+".",
                          "query":topic}]}
                    direct={**base,"scenes":[{**base["scenes"][0],"studio_motion":True}]}
                    adaptive={**base,"scenes":[{**base["scenes"][0],"studio_alternative":True,
                              "explainer":{"intent":"interaction","subject":subject,"target":target}}]}
                    env={"CREATOR_CLOUD":"0","CREATOR_COMPACT":"0","CREATOR_HYBRID_EXPLAINER":"1",
                         "CREATOR_STUDIO_MEDIA":str(media),"CREATOR_LOCAL_MUSIC":"","CREATOR_SEMANTIC_MODEL":"",
                         "CREATOR_WEB_HANDOFF":"","CREATOR_CONTINUOUS_ORIGINAL_MOTION":"0"}
                    with patch.dict(os.environ,env),patch("creator_studio.engine.speak",tone),patch("creator_studio.engine.search_stock",side_effect=AssertionError("network prohibited")):
                        a=render(direct,root/f"before-{idx}",360)
                        b=render(adaptive,root/f"after-{idx}",360)
                        (media/"manifest.json").write_text(json.dumps([item]))
                        c=render(adaptive,root/f"strong-{idx}",360)
                        (media/"manifest.json").write_text("[]")
                        d=render(adaptive,root/f"missing-{idx}",360)
                    decision=b["hybrid_review"]["alternative_decisions"][0]
                    strong=c["hybrid_review"]["alternative_decisions"][0]
                    print(topic,"weak",decision,"strong",strong,flush=True)
                    def motion(report):
                        r=report["hybrid_review"]
                        return (r["explainer_candidate_seconds"] or 0)+(r["studio_candidate_seconds"] or 0)
                    print("final decoded",motion(a),motion(b),motion(c),motion(d),"duration",b["duration"],flush=True)
                    self.assertEqual(decision["chosen"],"explainer")
                    self.assertGreaterEqual(motion(b),motion(a))
                    self.assertFalse(b["credits"])
                    self.assertIn("hybrid_direction_unverified",b["quality_review"]["blockers"])
                    self.assertFalse(b["hybrid_review"]["semantic_verified"])
                    self.assertEqual(d["hybrid_review"]["alternative_decisions"][0]["chosen"],"explainer")
                    self.assertFalse(d["credits"])
                    self.assertEqual(strong["chosen"],"studio" if idx==1 else "explainer")
                    if strong["chosen"]=="studio":
                        self.assertEqual(c["credits"][0]["source"],item["source"])
                    else:
                        self.assertFalse(c["credits"])
                    for tag,report in (("before",a),("after",b),("strong",c),("missing",d)):
                        self.assertAlmostEqual(report["duration"],a["duration"],delta=.1)
                        subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(root/f"{tag}-{idx}"/"final.mp4"),"-f","null","-"],check=True,timeout=30)
