"""Category-independent official search: actual encoded controlled exports."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from creator_studio import commons_reference as ref
from creator_studio.engine import render
from test_commons_reference import Response, fixture
from test_web_handoff import tone
from test_frame_motion import render_fixture


class VerifiedVideoSearchTests(unittest.TestCase):
    def test_actual_provider_metadata_and_bounds(self):
        path=Path(__file__).parent/"fixtures"/"commons_imageinfo_tracking.json"
        pages=json.loads(path.read_text())["pages"]
        for page in pages:
            info=page["imageinfo"][0];title=page["title"]
            # Use the actual file name without namespace, extension or parentheses.
            subject=title[5:].rsplit(".",1)[0].replace("_"," ")
            with patch("requests.get",return_value=Response(json.dumps({"query":{"pages":[page]}}).encode())) as get:
                search=ref.VerifiedVideoSearch()
                matches=search.discover(subject,subject)
                self.assertEqual(len(matches),1)
                self.assertEqual(matches[0]["license"],"CC-BY-3.0")
                self.assertEqual(matches[0]["provider_sha1"],info["sha1"])
                self.assertEqual(matches[0]["url"],info["url"].split("?")[0])
                self.assertNotIn("incategory:",get.call_args.kwargs["params"]["gsrsearch"])
                self.assertFalse(get.call_args.kwargs["allow_redirects"])
                self.assertEqual(search.discover(subject,subject),[])
        with patch("requests.get",return_value=Response(b"x"*(ref.MAX_RESPONSE+1))) as get:
            search=ref.VerifiedVideoSearch()
            for _ in range(20):
                self.assertEqual(search.discover("battery incategory:evil","context"),[])
            self.assertEqual(get.call_count,search.MAX_SEARCHES)
            self.assertNotIn("incategory:",get.call_args.kwargs["params"]["gsrsearch"])

    def test_limits_and_restrictions(self):
        pages=[]
        for i in range(5):
            _,_,page=fixture(f"Battery technology {i}.mp4",b"media")
            if i==0:
                page["imageinfo"][0]["extmetadata"]["Restrictions"]["value"]="restricted"
            if i==1:
                page["imageinfo"][0]["extmetadata"]["LicenseUrl"]["value"]="https://creativecommons.org/licenses/by-sa/4.0/"
            pages.append(page)
        with patch("requests.get",return_value=Response(json.dumps({"query":{"pages":pages}}).encode())):
            search=ref.VerifiedVideoSearch()
            search.remaining_bytes=11
            self.assertEqual(len(search.discover("battery technology","context")),2)
            self.assertEqual(search.remaining_bytes,1)
            self.assertEqual(search.discover("battery technology","context"),[])

    def test_size_mismatch_stops_stream_and_removes_partial_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/"clip.mp4"
            source,url,page=fixture("Battery.mp4",b"media")
            info=page["imageinfo"][0]
            match={"url":url,"asset_bytes":info["size"],"provider_sha1":info["sha1"]}
            for announced in (True,False):
                response=Response(b"media"+b"unexpected","video/mp4")
                if not announced:
                    response.headers.pop("Content-Length")
                with patch("requests.get",return_value=response):
                    with self.assertRaises(ValueError):
                        ref.download_verified(match,target)
                self.assertFalse(target.exists())

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_cross_topic_actual_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            for i,subject in enumerate(("battery technology","volcanic eruption","mountain railway")):
                with self.subTest(subject=subject):
                    root=Path(tmp)/str(i);root.mkdir()
                    raw=root/"raw.mp4";clip=root/"clip.mp4"
                    render_fixture(raw,i,"subject")
                    subprocess.run(["ffmpeg","-v","error","-y","-i",str(raw),"-vf","scale=640:640",
                                    "-c:v","libx264","-threads","1",str(clip)],check=True)
                    data=clip.read_bytes()
                    source,url,page=fixture(subject+".mp4",data)
                    page["imageinfo"][0]["extmetadata"]["LicenseUrl"]["value"]="https://creativecommons.org/licenses/by/3.0/"
                    narration=subject+" in motion."
                    spec={"title":subject,"format":"landscape","stock":True,"scenes":[{"heading":subject,"query":subject,"narration":narration}]}
                    def run_case(label,enabled,score=.5,tampered=False):
                        def http(address,**kwargs):
                            if address==ref.API:
                                q=kwargs["params"]["gsrsearch"]
                                # Simulate real category membership excluding CC-BY-3.0.
                                if "incategory:" in q:
                                    from test_license_discovery import response
                                    return response([])
                                return Response(json.dumps({"query":{"pages":[page]}}).encode())
                            if address==url:
                                return Response(data[:-1]+bytes([data[-1]^1]) if tampered else data,"video/mp4")
                            raise AssertionError("Unexpected network address")
                        env={"CREATOR_CLOUD":"0","CREATOR_COMMONS":"1","CREATOR_ARCHIVE":"0","CREATOR_OPENVERSE":"0",
                             "CREATOR_WEB_HANDOFF":"","CREATOR_LOCAL_MEDIA":"","CREATOR_STUDIO_MEDIA":"",
                             "CREATOR_SEMANTIC_MODEL":"fixture","CREATOR_COMMONS_LICENSE_DISCOVERY":"1",
                             "CREATOR_COMMONS_VERIFIED_SEARCH":str(int(enabled)),"CREATOR_MOTION_SELECTION":"1",
                             "CREATOR_INTERVAL_SELECTION":"0","CREATOR_PREFER_STUDIO_MOTION":"0"}
                        with patch.dict(os.environ,env),patch("creator_studio.engine.speak",tone),patch("creator_studio.engine.SemanticVerifier") as model,patch("creator_studio.engine.search_stock",return_value=[]),patch("creator_studio.engine.pexels.discover",return_value=[]),patch("requests.get",side_effect=http):
                            model.return_value.score.return_value=score
                            return render(spec,root/label,360)
                    before=run_case("before",False)
                    after=run_case("after",True)
                    bad=run_case("unrelated",True,.1)
                    tampered=run_case("tampered",True,tampered=True)
                    self.assertEqual(before["visual_sources"][0]["kind"],"editorial_illustration")
                    shot=after["visual_sources"][0]
                    self.assertEqual(shot["kind"],"stock_footage")
                    self.assertEqual(shot["asset_sha256"],hashlib.sha256(data).hexdigest())
                    self.assertEqual(shot["asset_license"],"CC-BY-3.0")
                    self.assertEqual(shot["discovery_category"],"all_supported_rights_verified_search")
                    for rejected in (bad,tampered):
                        self.assertEqual(rejected["visual_sources"][0]["kind"],"editorial_illustration")
                        self.assertEqual(rejected["credits"],[])
                    self.assertAlmostEqual(before["duration"],after["duration"],delta=.1)
                    for label in ("before","after"):
                        subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(root/label/"final.mp4"),"-f","null","-"],check=True,timeout=30)
                    a,b=(r["frame_motion_review"]["candidate_seconds"] for r in (before,after))
                    self.assertEqual(a,0.)
                    self.assertGreaterEqual(b,2.)
                    print(subject,"decoded motion",a,"->",b,flush=True)
