"""Replay oversized originals and official derivatives through actual exported bytes."""
import os
import hashlib
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from creator_studio import commons
from creator_studio.engine import render
from test_frame_motion import render_fixture
from test_license_discovery import TOPICS, page, response


def oversized(subject, license_url="https://creativecommons.org/publicdomain/zero/1.0/"):
    item = page("Test", subject, subject, license_url)
    info = item["imageinfo"][0]
    name = "Test.webm"
    base = "https://upload.wikimedia.org/wikipedia/commons/"
    info.update(url=base+"a/ab/"+name, mime="video/webm", size=commons.MAX_VIDEO_BYTES+1,
                descriptionurl="https://commons.wikimedia.org/wiki/File:"+name)
    info["derivatives"] = [{"src":base+"transcoded/a/ab/"+name+"/"+name+".720p.vp9.webm",
                            "transcodekey":"720p.vp9.webm", "type":'video/webm; codecs="vp9, opus"',
                            "width":720, "height":720, "bandwidth":250000}]
    return item


def provider_response(item, transcodes):
    return response([{"title":item["title"], ("videoinfo" if transcodes else "imageinfo"):item["imageinfo"]}])


class TranscodeTests(unittest.TestCase):
    def test_identity_and_budget_fail_closed(self):
        info=oversized("battery")["imageinfo"][0]
        d=info["derivatives"][0]
        self.assertEqual(len(commons.derivative_candidates(info["url"],[d])),1)
        for src in (d["src"].replace("upload.wikimedia.org","evil.example"),
                    d["src"].replace("Test.webm.720p","Other.webm.720p"),
                    d["src"].replace("/ab/","/ac/"),
                    d["src"]+"?url=foo",
                    d["src"].replace("Test.webm/","Test.webm%2F"),
                    d["src"].replace("Test.webm/","../Test.webm/")):
            self.assertEqual(commons.derivative_candidates(info["url"],[{**d,"src":src}]),[])
        for changes in ({"transcodekey":"720p.m3u8"},{"height":360},{"bandwidth":True},{"type":"application/dash+xml"}):
            self.assertEqual(commons.derivative_candidates(info["url"],[{**d,**changes}]),[])
        for status, headers in ((302,{"Content-Type":"video/webm","Content-Length":"10"}),
                                (200,{"Content-Type":"video/webm","Content-Length":str(commons.MAX_VIDEO_BYTES+1)}),
                                (200,{"Content-Type":"video/webm"}),(200,{"Content-Type":"text/html","Content-Length":"10"})):
            with patch.object(commons.requests,"head",return_value=Mock(status_code=status,headers=headers)) as call:
                budget=[1]
                self.assertIsNone(commons.bounded_derivative(info["url"],[d],budget))
                self.assertIsNone(commons.bounded_derivative(info["url"],[d],budget))
                self.assertEqual(call.call_count,1)
                self.assertFalse(call.call_args.kwargs["allow_redirects"])

    def test_render_budget_shared_across_discoveries(self):
        info=oversized("battery")["imageinfo"][0]
        shared=[1]
        with patch.object(commons.requests,"head",return_value=Mock(status_code=404,headers={})) as head:
            for _ in range(3):
                self.assertIsNone(commons.bounded_derivative(info["url"],info["derivatives"],[2],shared))
            self.assertEqual(head.call_count,1)
            self.assertEqual(shared,[0])

    def test_rights_and_subject_checked_before_network_probe(self):
        for subject,license_url in (("unrelated bus","https://creativecommons.org/publicdomain/zero/1.0/"),
                                    ("battery","https://creativecommons.org/licenses/by-sa/4.0/"),
                                    ("battery","")):
            item=oversized(subject,license_url)
            with patch.object(commons.requests,"get",return_value=provider_response(item,True)), \
                 patch.object(commons.requests,"head") as head:
                self.assertEqual(commons.discover_once("battery",True,license_category="CC-Zero",transcodes=True),[])
                head.assert_not_called()

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_cross_topic_real_export_from_bounded_derivative(self):
        def voice(text,path,*args,**kwargs):
            subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","sine=frequency=220:duration=3","-ar","24000",str(path)],check=True)
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            for i,(subject,_,description) in enumerate(TOPICS):
                source=root/f"source-{i}.mp4"
                render_fixture(source,i,"subject")
                derivative=root/f"variant-{i}.webm"
                subprocess.run(["ffmpeg","-v","error","-y","-i",str(source),"-vf","scale=720:720",
                                "-c:v","libvpx-vp9","-deadline","realtime","-cpu-used","8","-threads","2",str(derivative)],check=True)
                data=derivative.read_bytes()
                item=oversized(subject)
                info=item["imageinfo"][0]
                url=info["derivatives"][0]["src"]
                downloads=[]
                def get(request_url,**kwargs):
                    self.assertFalse(kwargs["allow_redirects"])
                    if request_url.endswith("/w/api.php"):
                        params=kwargs["params"]
                        if "filetype:video" not in params["gsrsearch"] or "CC-Zero" not in params["gsrsearch"]:
                            return response([])
                        return provider_response(item, params["prop"]=="videoinfo")
                    self.assertEqual(request_url,url)
                    downloads.append(request_url)
                    r=Mock(status_code=200,headers={"Content-Type":"video/webm","Content-Length":str(len(data))})
                    r.__enter__=Mock(return_value=r);r.__exit__=Mock(return_value=False)
                    r.iter_content.return_value=[data]
                    return r
                env={"CREATOR_CLOUD":"0","CREATOR_COMMONS":"1","CREATOR_COMMONS_LICENSE_DISCOVERY":"1",
                     "CREATOR_OPENVERSE":"0","CREATOR_ARCHIVE":"0","CREATOR_STUDIO_MEDIA":"","CREATOR_LOCAL_MEDIA":"",
                     "CREATOR_SEMANTIC_MODEL":"fixture","CREATOR_MOTION_SELECTION":"0"}
                spec={"title":subject,"format":"landscape","stock":True,
                      "scenes":[{"heading":subject,"narration":description+" is shown.","query":subject}]}
                results=[]
                for enabled,score in (("0",.5),("1",.5),("1",.1)):
                    with patch.dict(os.environ,{**env,"CREATOR_COMMONS_TRANSCODES":enabled}), \
                         patch("creator_studio.engine.speak",voice),patch("creator_studio.engine.SemanticVerifier") as verifier, \
                         patch("creator_studio.engine.search_stock",return_value=[]),patch("creator_studio.engine.pexels.discover",return_value=[]), \
                         patch.object(commons.requests,"get",side_effect=get), \
                         patch.object(commons.requests,"head",return_value=Mock(status_code=200,headers={"Content-Type":"video/webm","Content-Length":str(len(data))})) as head:
                        verifier.return_value.score.return_value=score
                        report=render(spec,root/f"out-{i}-{enabled}-{score}",360)
                        self.assertEqual(head.call_count,int(enabled))
                        results.append(report)
                before,after,negative=results
                self.assertNotEqual(before["visual_sources"][0]["kind"],"stock_footage")
                self.assertNotEqual(negative["visual_sources"][0]["kind"],"stock_footage")
                s=after["visual_sources"][0]
                self.assertEqual(s["kind"],"stock_footage")
                self.assertEqual(s["asset_source"],info["descriptionurl"])
                self.assertEqual(s["original_media_url"],info["url"])
                self.assertEqual(s["media_variant"],"720p.vp9.webm")
                self.assertEqual(s["variant_media_url"],url)
                self.assertEqual(s["variant_sha256"],hashlib.sha256(data).hexdigest())
                self.assertEqual(s["variant_actual_dimensions"],[720,720])
                self.assertEqual(s["variant_actual_bytes"],len(data))
                self.assertEqual(s["asset_license"],"CC0")
                self.assertTrue(s["semantic_evidence"]["accepted"])
                self.assertAlmostEqual(before["duration"],after["duration"],delta=.1)
                self.assertGreater(after["frame_motion_review"]["candidate_seconds"],before["frame_motion_review"]["candidate_seconds"])
                self.assertEqual(len(downloads),2)
                print(subject,"motion",before["frame_motion_review"]["candidate_seconds"],"->",after["frame_motion_review"]["candidate_seconds"],"seconds",flush=True)
