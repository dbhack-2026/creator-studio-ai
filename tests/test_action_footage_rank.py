"""Action-first reservations: replayed rights metadata and actual decoded exports."""
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import shutil

from creator_studio import commons_reference as ref
from creator_studio.engine import render, run
from creator_studio.visual_plan import contextual_rank
from test_frame_motion import render_fixture
from test_structured_footage import page_for, response, Response
from test_web_handoff import tone

CASES = (
    ("industrial rotor", "rotates", "factory", "rotating"),
    ("glacier ice", "fractures", "mountains", "fracturing"),
    ("commuter train", "arrives", "station", "arriving"),
)

class ActionFootageRankTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_action_first_reservations_with_decoded_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for i, (subject, action, setting, variant) in enumerate(CASES):
                with self.subTest(subject=subject):
                    media = root / str(i)
                    media.mkdir()
                    data = {}
                    for mode in ("static", "subject"):
                        raw, clip = media / (mode+"-raw.mp4"), media / (mode+".mp4")
                        render_fixture(raw, i, mode)
                        run(["ffmpeg","-v","error","-y","-i",str(raw),"-vf","scale=640:640",
                             "-c:v","libx264","-threads","1",str(clip)])
                        data[mode] = clip.read_bytes()
                    pages = [page_for(subject+" "+setting+" "+name,data["static"])
                             for name in ("overview","detail")]
                    good = page_for(subject+" "+variant,data["subject"])
                    pages.append(good)
                    narration = f"{subject} {action} in the {setting}."
                    query = f"{subject} {action} {setting}"
                    spec = {"schema_version":1,"title":subject,"stock":True,"format":"landscape",
                            "scenes":[{"scene_id":"scene-01","subject":subject,"action":action,
                                       "setting":setting,"narration":narration,
                                       "media_strategy":"adaptive","visual_goal":"show_action",
                                       "graphic":{"layout":"sequence","labels":[subject,action]}}]}
                    env = {"CREATOR_CLOUD":"0","CREATOR_COMMONS":"1","CREATOR_ARCHIVE":"0",
                           "CREATOR_OPENVERSE":"0","CREATOR_LOCAL_MEDIA":"","CREATOR_STUDIO_MEDIA":"",
                           "CREATOR_SEMANTIC_MODEL":"fixture","CREATOR_COMMONS_VERIFIED_SEARCH":"1",
                           "CREATOR_COMMONS_LICENSE_DISCOVERY":"0","CREATOR_WEB_HANDOFF":"",
                           "CREATOR_MOTION_SELECTION":"0","CREATOR_SCHEMATIC_3D":"0"}
                    def execute(label, baseline=False, negative=False):
                        downloads, searches = [], []
                        def transport(address, **kwargs):
                            if address == ref.API:
                                searches.append(kwargs["params"]["gsrsearch"])
                                return response(pages if len(searches)==1 else [])
                            for page in pages:
                                if address == page["imageinfo"][0]["url"]:
                                    downloads.append(address)
                                    return Response(data["subject" if page is good else "static"],"video/mp4")
                            raise AssertionError("Unexpected request")
                        def score(image,text):
                            return .5 if sum(image.convert("L").histogram()[200:]) > 100 and not (negative and text==narration) else .1
                        rank = ref._action_rank if not baseline else lambda items,q,n,a: contextual_rank(items,q,n)
                        with patch.dict(os.environ,env), patch.object(ref,"_action_rank",rank), \
                             patch("creator_studio.engine.speak",tone), patch("creator_studio.engine.SemanticVerifier") as model, \
                             patch("creator_studio.engine.search_stock",return_value=[]), \
                             patch("creator_studio.engine.pexels.discover",return_value=[]), \
                             patch("creator_studio.commons.discover",return_value=[]), patch("requests.get",side_effect=transport):
                            model.return_value.score.side_effect = score
                            out = media / label
                            result = render(spec,out,360)
                        run(["ffmpeg","-v","error","-xerror","-i",str(out/"final.mp4"),"-f","null","-"])
                        return result,downloads,searches
                    before, bd, bs = execute("before",baseline=True)
                    after, ad, ats = execute("after")
                    neg, nd, ns = execute("negative",negative=True)
                    self.assertFalse(before["credits"])
                    self.assertFalse(neg["credits"])
                    self.assertEqual(after["visual_sources"][0]["asset_sha256"],hashlib.sha256(data["subject"]).hexdigest())
                    self.assertEqual(ad[0],good["imageinfo"][0]["url"])
                    self.assertLessEqual(len(ad),len(bd))
                    self.assertLessEqual(len(ats),len(bs))
                    self.assertAlmostEqual(before["duration"],after["duration"],delta=.1)
                    b,a = [r["frame_motion_review"]["candidate_seconds"] for r in (before,after)]
                    self.assertGreater(a,b)
                    print(subject,"decoded motion",b,"->",a,"downloads",len(bd),"->",len(ad),flush=True)

    def test_no_boost_for_negation_and_unchanged_legacy(self):
        items = [{"title":"rotor factory"},{"title":"rotor not rotating"}]
        self.assertEqual(ref._action_rank(items,"rotor","rotor rotates",""),contextual_rank(items,"rotor","rotor rotates"))
        self.assertEqual(ref._action_rank(items,"rotor factory","rotor rotates", "rotates")[0],items[0])
