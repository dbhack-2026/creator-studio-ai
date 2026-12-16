"""Actual rendered fixtures, plus fail-closed handoff checks; no external requests."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from creator_studio.engine import render
from creator_studio.web_handoff import candidates, copy_verified, discovery_plan, load_handoff, search_reference, shot_key
from test_frame_motion import render_fixture


def entry(path, query, narration, index=1):
    return {"status":"operator_reviewed", "acquisition":"official_download", "restrictions_cleared":True,
            "source":f"https://mixkit.co/free-stock-video/test-fixture-{index}/",
            "license":"Mixkit Stock Video Free License", "license_url":"https://mixkit.co/license/modal/videoFree/",
            "creator":"Synthetic fixture (not provider media)", "title":query,
            "file":path.name, "sha256":hashlib.sha256(path.read_bytes()).hexdigest(), "shot_key":shot_key(query,narration)}


def write_manifest(root, entries):
    path=root/"manifest.json"
    path.write_text(json.dumps({"version":1,"items":entries}))
    return path


def tone(text,path,*args,**kwargs):
    subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","sine=frequency=220:duration=3","-ar","24000",str(path)],check=True)


def render_case(root, query, narration, manifest, score=.5, resolution=360, voice=tone, semantic=True):
    env={"CREATOR_CLOUD":"0","CREATOR_COMMONS":"0","CREATOR_ARCHIVE":"0","CREATOR_OPENVERSE":"0",
         "CREATOR_LOCAL_MEDIA":"","CREATOR_STUDIO_MEDIA":"","CREATOR_SEMANTIC_MODEL":"fixture" if semantic else "",
         "CREATOR_WEB_HANDOFF":str(manifest or ""), "CREATOR_MOTION_SELECTION":"1","CREATOR_INTERVAL_SELECTION":"0",
         "CREATOR_PREFER_STUDIO_MOTION":"0"}
    spec={"title":query,"format":"landscape","stock":True,"scenes":[{"query":query,"heading":query,"narration":narration}]}
    with patch.dict(os.environ,env), patch("creator_studio.engine.speak",voice), \
         patch("creator_studio.engine.SemanticVerifier") as model, \
         patch("creator_studio.engine.search_stock",return_value=[]), patch("creator_studio.engine.pexels.discover",return_value=[]):
        model.return_value.score.return_value=score
        result=render(spec,root,resolution)
        return result, model.return_value.score.call_count


class WebHandoffTests(unittest.TestCase):
    def test_references_do_not_authorize_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ref=search_reference("battery","The battery moves.","https://example.com/video","Battery",
                                 '<video src="https://example.com/clip.mp4"></video>')
            self.assertTrue(ref["references"][0]["reference_only"])
            self.assertEqual(load_handoff(write_manifest(root,[ref])),[])

    def test_generic_search_plan(self):
        scenes=[{"query":q,"narration":n} for q,n in (("battery","Cells store chemical energy."),("volcano","Hot ash rises."),("railway","Trains traverse mountains."))]
        plan=discovery_plan(scenes)
        self.assertEqual(len(plan),3)
        for scene,item in zip(scenes,plan):
            self.assertEqual(item["shot_key"],shot_key(scene["query"],scene["narration"]))
            self.assertEqual(item["queries"][0],scene["query"])
            self.assertLessEqual(len(item["queries"]),2)
            self.assertEqual(item["status"],"reference_only")

    def test_rights_and_path_and_content_are_bound(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            clip=root/"clip.mp4"
            clip.write_bytes(b"fixture")
            item=entry(clip,"battery","The battery moves.")
            for changes in ({"status":"reference_only"},{"restrictions_cleared":False},{"license":"unknown"},
                            {"source":"https://mixkit.co.evil.test/free-stock-video/test-1/"},
                            {"license_url":"https://evil.test/"},{"file":"../clip.mp4"},
                            {"creator":""},{"acquisition":"scrape"}):
                self.assertEqual(load_handoff(write_manifest(root,[{**item,**changes}])),[])
            (root/"link.mp4").symlink_to(clip)
            self.assertEqual(load_handoff(write_manifest(root,[{**item,"file":"link.mp4"}])),[])
            items=load_handoff(write_manifest(root,[item,{**item,"source":"https://mixkit.co/free-stock-video/test-2/"}]))
            self.assertEqual(len(items),1)
            self.assertEqual(candidates(items,"battery","A different claim."),[])
            self.assertEqual(candidates(items,"volcano","The battery moves."),[])
            out=root/"out.mp4"
            copy_verified(items[0],out)
            self.assertEqual(out.read_bytes(),b"fixture")
            clip.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                copy_verified(items[0],out)
            self.assertFalse(out.exists())
            clip.unlink()
            clip.symlink_to(root/"missing")
            with self.assertRaises(OSError):
                copy_verified(items[0],out)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_disguised_playlist_is_not_decoded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            clip=root/"not-video.mp4"
            clip.write_text("#EXTM3U\n#EXTINF:5,\nhttps://example.invalid/remote.mp4\n")
            query,narration="battery","The battery moves."
            manifest=write_manifest(root,[entry(clip,query,narration)])
            result,calls=render_case(root/"render",query,narration,manifest)
            self.assertEqual(result["visual_sources"][0]["kind"],"editorial_illustration")
            self.assertEqual(calls,0)
            disabled,calls=render_case(root/"disabled",query,narration,manifest,semantic=False)
            self.assertEqual(disabled["visual_sources"][0]["kind"],"editorial_illustration")
            self.assertEqual(calls,0)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_actual_cross_topic_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for i,query in enumerate(("battery technology","volcanic eruption","mountain railway")):
                with self.subTest(query=query):
                    media=root/str(i)
                    media.mkdir()
                    raw=media/"raw.mp4"
                    clip=media/"clip.mp4"
                    render_fixture(raw,i,"subject")
                    subprocess.run(["ffmpeg","-v","error","-y","-i",str(raw),"-vf","scale=640:640",
                                    "-c:v","libx264","-threads","1",str(clip)],check=True)
                    narration=query+" in motion."
                    manifest=write_manifest(media,[entry(clip,query,narration,i+1)])
                    before,c0=render_case(media/"before",query,narration,None)
                    after,c1=render_case(media/"after",query,narration,manifest)
                    rejected,c2=render_case(media/"rejected",query,narration,manifest,score=.1)
                    self.assertEqual(before["visual_sources"][0]["kind"],"editorial_illustration")
                    self.assertEqual(after["visual_sources"][0]["asset_provider"],"web_handoff")
                    self.assertEqual(after["visual_sources"][0]["asset_sha256"],entry(clip,query,narration)["sha256"])
                    self.assertEqual(rejected["visual_sources"][0]["kind"],"editorial_illustration")
                    self.assertEqual(c0,0)
                    self.assertEqual(c1,6)
                    self.assertGreater(c2,0)
                    b,a=(x["frame_motion_review"]["candidate_seconds"] for x in (before,after))
                    print(query, "decoded candidate motion seconds",b,"->",a,flush=True)
                    self.assertGreater(a,b)
                    self.assertAlmostEqual(before["duration"],after["duration"],delta=.1)
                    self.assertFalse(after["frame_motion_review"]["purposeful_motion_verified"])


if __name__=="__main__":
    unittest.main()
