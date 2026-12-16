"""Replay rights-saturated provider results, then actually render the selected bytes."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from creator_studio import commons
from creator_studio.engine import render
from creator_studio.visual_plan import capabilities
from test_frame_motion import render_fixture


TOPICS = (("battery technology", "Battery prototype", "Battery technology"),
          ("volcanic eruption", "Volcanic landscape", "Volcanic eruption"),
          ("mountain railway", "Railway journey", "Mountain railway"))


def page(name, title, description, license_url, *, restriction=None):
    meta = {"Artist": {"value": "Fixture creator"}, "LicenseUrl": {"value": license_url},
            "ImageDescription": {"value": description}}
    if restriction:
        meta["Restrictions"] = {"value": restriction}
    return {"title": title, "imageinfo": [{"width": 1920, "height": 1080, "size": 10000,
            "mime": "video/mp4", "url": "https://upload.wikimedia.org/wikipedia/commons/"+name+".mp4",
            "descriptionurl": "https://commons.wikimedia.org/wiki/File:"+name+".mp4",
            "extmetadata": meta}]}


def response(pages):
    r = Mock(status_code=200)
    r.json.return_value = {"query": {"pages": dict(enumerate(pages))}}
    return r


class LicenseDiscoveryTests(unittest.TestCase):
    def test_canonical_deeds_do_not_widen_rights(self):
        for url in ("http://creativecommons.org/publicdomain/zero/1.0/deed.en",
                    "https://creativecommons.org/publicdomain/zero/1.0/"):
            self.assertEqual(commons.canonical_license_url(url), "https://creativecommons.org/publicdomain/zero/1.0/")
        for url in ("https://creativecommons.org/licenses/by-sa/4.0/deed.en",
                    "https://creativecommons.org/licenses/by-nc/4.0/",
                    "https://creativecommons.org.evil.test/licenses/by/4.0/",
                    "https://creativecommons.org/licenses/by/4.0/?x=1",
                    "https://creativecommons.org/licenses/by/4.0/../../"):
            self.assertEqual(commons.canonical_license_url(url), "")

    def test_new_plan_replaces_redundant_commons_queries(self):
        cb = {name: Mock(return_value=[]) for name in
              ("pexels_video", "pexels_photo", "commons_video", "commons_photo",
               "archive_video", "openverse_photo", "studio", "local")}
        args = dict(subject="mountain railway", narration="Trains climb steep valleys.",
                    orientation="portrait", cloud=False, semantic=True, enabled={"commons"})
        plan = capabilities(**args, **cb, license_first=True)
        self.assertEqual([step.kind for step in plan if step.name=="commons"], ["video","image"])
        self.assertFalse(any(c.called for c in cb.values()))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_cross_topic_replayed_search_and_actual_export(self):
        # Test audio and a deterministic verifier exercise the pipeline, not neural
        # voice or semantic-model accuracy. Images/videos and decode are real.
        def voice(text,path,*args,**kwargs):
            subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i",
                            "sine=frequency=220:duration=3","-ar","24000",str(path)],check=True)
            return []
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for i,(subject,title,description) in enumerate(TOPICS):
                with self.subTest(subject=subject):
                    clip = root/f"source-{i}.mp4"
                    render_fixture(clip,i,"subject")
                    data = clip.read_bytes()
                    good = page("good",title,description,"https://creativecommons.org/publicdomain/zero/1.0/deed.en")
                    wrong = page("unrelated","Unrelated bus","Unrelated roads","https://creativecommons.org/licenses/by/4.0/")
                    bad = page("sa",subject,subject,"https://creativecommons.org/licenses/by-sa/4.0/")
                    restricted = page("restricted",subject,subject,"https://creativecommons.org/licenses/by/4.0/",restriction="personality rights")
                    requests_seen=[]
                    def get(url,**kwargs):
                        if url.endswith("/w/api.php"):
                            q=kwargs["params"]["gsrsearch"]
                            requests_seen.append(q)
                            self.assertFalse(kwargs["allow_redirects"])
                            if "filetype:video" not in q:
                                return response([])
                            if 'incategory:"CC-Zero"' in q:
                                return response([wrong,restricted,bad,good])
                            return response([bad]*8)
                        self.assertEqual(url,good["imageinfo"][0]["url"])
                        r=Mock(status_code=200,headers={"Content-Type":"video/mp4"})
                        r.__enter__=Mock(return_value=r)
                        r.__exit__=Mock(return_value=False)
                        r.iter_content.return_value=[data]
                        return r
                    spec={"title":subject,"format":"landscape","stock":True,
                          "scenes":[{"heading":subject,"narration":description+" is shown.","query":subject}]}
                    env={"CREATOR_CLOUD":"0","CREATOR_COMMONS":"1","CREATOR_OPENVERSE":"0",
                         "CREATOR_ARCHIVE":"0","CREATOR_STUDIO_MEDIA":"","CREATOR_LOCAL_MEDIA":"",
                         "CREATOR_SEMANTIC_MODEL":"fixture","CREATOR_MOTION_SELECTION":"0"}
                    results=[]
                    for enabled in ("0","1"):
                        with patch.dict(os.environ,{**env,"CREATOR_COMMONS_LICENSE_DISCOVERY":enabled}), \
                             patch("creator_studio.engine.speak",voice), \
                             patch("creator_studio.engine.SemanticVerifier") as verifier, \
                             patch("creator_studio.engine.search_stock",return_value=[]), \
                             patch("creator_studio.engine.pexels.discover",return_value=[]), \
                             patch.object(commons.requests,"get",side_effect=get):
                            verifier.return_value.score.return_value=.5
                            results.append(render(spec,root/f"{i}-{enabled}",360))
                    before,after=results
                    self.assertNotEqual(before["visual_sources"][0]["kind"],"stock_footage")
                    shot=after["visual_sources"][0]
                    self.assertEqual(shot["kind"],"stock_footage")
                    self.assertEqual(shot["asset_license"],"CC0")
                    self.assertEqual(shot["discovery_category"],"CC-Zero")
                    self.assertEqual(shot["asset_source"],good["imageinfo"][0]["descriptionurl"])
                    self.assertTrue(shot["semantic_evidence"]["accepted"])
                    self.assertEqual(len(after["credits"]),1)
                    self.assertGreater(after["frame_motion_review"]["candidate_screen_fraction"],
                                       before["frame_motion_review"]["candidate_screen_fraction"]+.3)
                    print(subject,"decoded motion",before["frame_motion_review"]["candidate_screen_fraction"],
                          "->",after["frame_motion_review"]["candidate_screen_fraction"],flush=True)
                    self.assertEqual(sum("incategory:" in q for q in requests_seen),2)


if __name__=="__main__":
    unittest.main()
