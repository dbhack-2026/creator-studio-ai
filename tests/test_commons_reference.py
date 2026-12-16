"""Exact source resolution: controlled HTTP responses, real FFmpeg exports."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import quote

from creator_studio import commons_reference as ref
from creator_studio.engine import render
from creator_studio.web_handoff import search_reference
from test_web_handoff import write_manifest, tone
from test_frame_motion import render_fixture


class Response:
    def __init__(self,data,mime="application/json"):
        self.data=data
        self.status_code=200
        self.headers={"Content-Type":mime,"Content-Length":str(len(data))}
    def __enter__(self): return self
    def __exit__(self,*args): pass
    def iter_content(self,size):
        for i in range(0,len(self.data),size):
            yield self.data[i:i+size]


def fixture(title,data):
    filename=quote(title.replace(" ","_"),safe="")
    shard=hashlib.md5(title.replace(" ","_").encode(),usedforsecurity=False).hexdigest()[:2]
    url="https://upload.wikimedia.org/wikipedia/commons/"+shard[0]+"/"+shard+"/"+filename
    info={"url":url,"mime":"video/mp4","size":len(data),"width":640,"height":640,
          "sha1":hashlib.sha1(data).hexdigest(),"extmetadata":{
              "Artist":{"value":"Fixture creator"},"LicenseUrl":{"value":"https://creativecommons.org/licenses/by/4.0/"},
              "Restrictions":{"value":""},"ImageDescription":{"value":title}}}
    page={"ns":6,"title":"File:"+title,"imageinfo":[info]}
    source="https://commons.wikimedia.org/wiki/File%3A"+filename
    info["descriptionurl"]=source
    return source,url,page


class ExactReferenceTests(unittest.TestCase):
    def test_exact_identity_rights_and_bounded_api(self):
        source,url,page=fixture("Battery demo.mp4",b"clip")
        for bad in (source+"?query=1",source+"#x",source.replace("commons.wikimedia.org","commons.wikimedia.org.evil.test"),
                    source.replace("Battery","Battery%2F"),source.replace("Battery","Battery%7C")):
            self.assertIsNone(ref.file_title(bad))
        good=lambda p: Response(json.dumps({"query":{"pages":[p]}}).encode())
        with patch("requests.get",return_value=good(page)) as get:
            match=ref.resolve(source)
            self.assertEqual(match["url"],url)
            self.assertEqual(match["license"],"CC-BY-4.0")
            self.assertEqual(get.call_args.args[0],ref.API)
            self.assertFalse(get.call_args.kwargs["allow_redirects"])
        for edit in ("unknown_license","no_artist","restrictions","oversize","wrong_title","foreign_url","wrong_filename","missing_hash","wrong_source"):
            bad=json.loads(json.dumps(page))
            info=bad["imageinfo"][0]
            if edit=="unknown_license": info["extmetadata"]["LicenseUrl"]["value"]="https://creativecommons.org/licenses/by-sa/4.0/"
            if edit=="no_artist": info["extmetadata"]["Artist"]["value"]=""
            if edit=="restrictions": info["extmetadata"]["Restrictions"]["value"]="copyright"
            if edit=="oversize": info["size"]=ref.MAX_BYTES+1
            if edit=="wrong_title": bad["title"]="File:Other.mp4"
            if edit=="foreign_url": info["url"]=url.replace("upload.wikimedia.org","evil.test")
            if edit=="wrong_filename": info["url"]=url.replace("Battery","Wrong")
            if edit=="missing_hash": info["sha1"]=""
            if edit=="wrong_source": info["descriptionurl"]="https://evil.test/wiki/File:Battery_demo.mp4"
            with patch("requests.get",return_value=good(bad)):
                self.assertIsNone(ref.resolve(source),edit)
        with patch("requests.get",return_value=Response(b"x"*(ref.MAX_RESPONSE+1))):
            self.assertIsNone(ref.resolve(source))

    def test_observed_official_tracking_urls(self):
        fixture_path=Path(__file__).parent/"fixtures"/"commons_imageinfo_tracking.json"
        captured=json.loads(fixture_path.read_text())
        for page in captured["pages"]:
            info=page["imageinfo"][0]
            source=info["descriptionurl"]
            expected=info["url"].split("?")[0]
            with patch("requests.get",return_value=Response(json.dumps({"query":{"pages":[page]}}).encode())):
                match=ref.resolve(source)
                self.assertEqual(match["url"],expected)
                self.assertEqual(match["license"],"CC-BY-3.0")
                self.assertEqual(match["provider_sha1"],info["sha1"])
                self.assertEqual(match["asset_bytes"],info["size"])
            title=page["title"]
            fields=info["url"].split("?")[1].split("&")
            self.assertEqual(ref.original_url(expected+"?"+"&".join(reversed(fields)),title),expected)
            for bad in (expected+"?",expected+"?"+fields[0],info["url"]+"&redirect=evil",
                        info["url"]+"&"+fields[0],info["url"].replace("original","thumb"),
                        info["url"].replace("utm_source=","utm%5fsource="),
                        info["url"]+"#fragment",info["url"].replace("upload.wikimedia.org","upload.wikimedia.org.evil.test"),
                        info["url"].replace("/wikipedia/commons/","/wikipedia/commons/thumb/")):
                self.assertIsNone(ref.original_url(bad,title),bad)
            wrong_shard=expected.replace("/"+expected.split("/")[-3]+"/"+expected.split("/")[-2]+"/","/a/ab/")
            self.assertIsNone(ref.original_url(wrong_shard,title))

    def test_lookup_budget_and_shot_binding(self):
        items=[search_reference("battery","Cells move.",f"https://commons.wikimedia.org/wiki/File:Battery_{i}.mp4","ref") for i in range(6)]
        discovery=ref.ReferenceDiscovery(items)
        with patch.object(ref,"resolve",return_value=None) as resolver:
            self.assertEqual(discovery.discover("battery","Other narration."),[])
            self.assertEqual(resolver.call_count,0)
            discovery.discover("battery","Cells move.")
            discovery.discover("battery","Cells move.")
            discovery.discover("battery","Cells move.")
            self.assertEqual(resolver.call_count,4)

    def test_aggregate_byte_budget(self):
        items=[search_reference("battery","Cells move.",f"https://commons.wikimedia.org/wiki/File:Battery_{i}.mp4","ref") for i in range(2)]
        with patch.object(ref,"resolve",side_effect=lambda source: {"asset_bytes":ref.MAX_BYTES//2+1}):
            self.assertEqual(len(ref.ReferenceDiscovery(items).discover("battery","Cells move.")),1)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_actual_export_before_after_and_negative(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for i,query in enumerate(("battery technology","volcanic eruption","mountain railway")):
                with self.subTest(query=query):
                    work=root/str(i);work.mkdir()
                    raw=work/"raw.mp4";clip=work/"video.mp4"
                    render_fixture(raw,i,"subject")
                    subprocess.run(["ffmpeg","-v","error","-y","-i",str(raw),"-vf","scale=640:640","-c:v","libx264","-threads","1",str(clip)],check=True)
                    data=clip.read_bytes()
                    source,url,page=fixture(query+".mp4",data)
                    page["imageinfo"][0]["url"]=url+"?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=original"
                    narration=query+" in motion."
                    manifest=write_manifest(work,[search_reference(query,narration,source,query)])
                    spec={"title":query,"format":"landscape","stock":True,"scenes":[{"query":query,"heading":query,"narration":narration}]}
                    def run_case(label,enable,score=.5,tamper=False):
                        def http(address,**kwargs):
                            if address==ref.API:
                                return Response(json.dumps({"query":{"pages":[page]}}).encode())
                            if address==url:
                                return Response(data[:-1]+bytes([data[-1]^1]) if tamper else data,"video/mp4")
                            raise AssertionError("Unexpected address "+address)
                        env={"CREATOR_CLOUD":"0","CREATOR_COMMONS":"1","CREATOR_ARCHIVE":"0","CREATOR_OPENVERSE":"0",
                             "CREATOR_LOCAL_MEDIA":"","CREATOR_STUDIO_MEDIA":"","CREATOR_SEMANTIC_MODEL":"fixture",
                             "CREATOR_WEB_HANDOFF":str(manifest),"CREATOR_COMMONS_REFERENCES":str(int(enable)),
                             "CREATOR_MOTION_SELECTION":"1","CREATOR_INTERVAL_SELECTION":"0","CREATOR_PREFER_STUDIO_MOTION":"0"}
                        with patch.dict(os.environ,env),patch("creator_studio.engine.speak",tone),patch("creator_studio.engine.SemanticVerifier") as model,patch("creator_studio.engine.search_stock",return_value=[]),patch("creator_studio.engine.pexels.discover",return_value=[]),patch("creator_studio.commons.discover",return_value=[]),patch("creator_studio.commons.discover_video",return_value=[]),patch("creator_studio.commons.discover_licensed",return_value=[]),patch("creator_studio.commons.discover_licensed_video",return_value=[]),patch("requests.get",side_effect=http) as transport:
                            model.return_value.score.return_value=score
                            result=render(spec,work/label,360)
                            return result,transport.call_count
                    before,n0=run_case("before",False)
                    after,n1=run_case("after",True)
                    rejected,n2=run_case("unrelated",True,.1)
                    corrupted,n3=run_case("corrupt",True,tamper=True)
                    self.assertEqual(n0,0)
                    self.assertEqual((n1,n2,n3),(2,2,2))
                    self.assertEqual(before["visual_sources"][0]["kind"],"editorial_illustration")
                    self.assertEqual(after["visual_sources"][0]["kind"],"stock_footage")
                    self.assertEqual(after["visual_sources"][0]["asset_sha256"],hashlib.sha256(data).hexdigest())
                    self.assertEqual(after["visual_sources"][0]["acquisition"],"commons_exact_reference")
                    for item in (rejected,corrupted):
                        self.assertEqual(item["visual_sources"][0]["kind"],"editorial_illustration")
                    b,a=(r["frame_motion_review"]["candidate_seconds"] for r in (before,after))
                    self.assertGreater(a,b)
                    print(query,"reference footage candidate motion",b,"->",a,"seconds",flush=True)


if __name__=="__main__":
    unittest.main()
