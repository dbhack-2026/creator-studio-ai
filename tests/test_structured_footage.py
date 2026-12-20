"""Controlled API replay, actual codec output; no live footage/CLIP claims."""
import copy
import hashlib
import json
import os
import shutil
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import quote
from PIL import Image, ImageChops, ImageStat

from creator_studio import commons_reference as ref
from creator_studio.engine import render, run, speak
from creator_studio.web_handoff import shot_key

CASES = [
    ("wind turbine", "blades rotate", "offshore", "Wind turbine blades rotate and generate electricity."),
    ("river glacier", "ice fractures", "mountains", "River glacier ice fractures as it moves downhill."),
    ("commuter railway", "trains arrive", "station", "Commuter railway trains arrive carrying passengers."),
]


class Response:
    def __init__(self, data, mime="application/json"):
        self.data = data
        self.status_code = 200
        self.headers = {"Content-Type": mime, "Content-Length": str(len(data))}
    def __enter__(self):
        return self
    def __exit__(self, *args):
        pass
    def iter_content(self, size):
        for offset in range(0, len(self.data), size):
            yield self.data[offset:offset+size]


def page_for(subject, data, description=""):
    name = subject.replace(" ", "_") + ".mp4"
    shard = hashlib.md5(name.encode(), usedforsecurity=False).hexdigest()[:2]
    url = f"https://upload.wikimedia.org/wikipedia/commons/{shard[0]}/{shard}/{quote(name)}"
    source = "https://commons.wikimedia.org/wiki/File:" + quote(name)
    return {"ns":6, "title":"File:" + name.replace("_"," "), "imageinfo":[{
        "url":url, "descriptionurl":source, "mime":"video/mp4", "size":len(data),
        "width":640,"height":640,"sha1":hashlib.sha1(data).hexdigest(),
        "extmetadata":{"Artist":{"value":"Synthetic test fixture"},
            "LicenseUrl":{"value":"https://creativecommons.org/licenses/by/4.0/"},
            "Restrictions":{"value":""},"ImageDescription":{"value":description}}}]}


def response(pages):
    return Response(json.dumps({"query":{"pages":pages}}).encode())


class StructuredFootageTests(unittest.TestCase):
    def test_subject_binding_bounded_retry_and_rights(self):
        for subject, action, setting, narration in CASES:
            with self.subTest(subject=subject):
                query = f"{subject} {action} {setting}"
                page = page_for(subject, b"fixture", action)
                bad = copy.deepcopy(page)
                bad["imageinfo"][0]["extmetadata"]["Restrictions"]["value"]="restricted"
                unrelated = page_for("unrelated topic", b"fixture")
                with patch("requests.get", side_effect=[response([bad,unrelated]), response([page])]) as get:
                    search = ref.VerifiedVideoSearch()
                    result = search.discover(query, narration, subject=subject, action=action, setting=setting)
                    self.assertEqual(len(result), 1)
                    self.assertEqual(result[0]["shot_key"],shot_key(query,narration))
                    self.assertEqual(search.remaining, 10)
                    self.assertEqual(search.remaining_bytes,ref.MAX_BYTES-len(b"fixture"))
                    self.assertEqual(get.call_args_list[0].kwargs["params"]["gsrsearch"],query+" filetype:video")
                    self.assertEqual(get.call_args_list[1].kwargs["params"]["gsrsearch"],subject+" filetype:video")
                    self.assertFalse(get.call_args.kwargs["allow_redirects"])
                search = ref.VerifiedVideoSearch()
                search.remaining = 2
                with patch("requests.get", return_value=response([])) as get:
                    self.assertEqual(search.discover(query,narration,subject=subject,action=action,
                                                      setting=setting,future_shots=1),[])
                    self.assertEqual(get.call_count,1)
                with patch("requests.get", return_value=response([page])) as get:
                    self.assertEqual(ref.VerifiedVideoSearch().discover(query,narration),[])
                    self.assertEqual(get.call_count,1)

    def test_actual_three_topic_before_after_and_rejected_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for i,(subject,action,setting,narration) in enumerate(CASES):
                with self.subTest(subject=subject):
                    clip=root/f"motion-{i}.mp4"
                    pattern=("testsrc2","testsrc","testsrc2")[i]
                    run(["ffmpeg","-v","error","-f","lavfi","-i",f"{pattern}=s=640x640:r=30",
                         "-t","8","-vf",f"hue=h={i*90}","-pix_fmt","yuv420p","-c:v","libx264","-threads","1",str(clip)])
                    data=clip.read_bytes()
                    page=page_for(subject,data,action)
                    url=page["imageinfo"][0]["url"]
                    query=f"{subject} {action} {setting}"
                    spec={"schema_version":1,"title":subject,"format":"landscape","stock":True,
                          "scenes":[{"scene_id":"scene-01","subject":subject,"action":action,
                            "setting":setting,"narration":narration,"media_strategy":"adaptive",
                            "visual_goal":"show_action","graphic":{"layout":"sequence",
                            "labels":[subject,action]}}]}
                    def transport(address,**kwargs):
                        if address==ref.API:
                            return response([page])
                        if address==url:
                            return Response(data,"video/mp4")
                        raise AssertionError("Unexpected network request")
                    def voice(text,path,*args,**kwargs):
                        if shutil.which("espeak-ng") or shutil.which("espeak"):
                            return speak(text,path,*args,**kwargs)
                        # Actual local speech fallback; no neural voice claim.
                        run(["ffmpeg","-v","error","-f","lavfi","-i",
                             "flite=text="+text+":voice=slt","-ar","24000",str(path)])
                        return []
                    original=ref.VerifiedVideoSearch.discover
                    def legacy(self,q,n,**kwargs):
                        return original(self,q,n)
                    def attempt(label, old=False, context_ok=True):
                        with patch.dict(os.environ, {"CREATOR_CLOUD":"0","CREATOR_COMMONS":"1",
                            "CREATOR_COMMONS_VERIFIED_SEARCH":"1","CREATOR_ARCHIVE":"0","CREATOR_OPENVERSE":"0",
                            "CREATOR_LOCAL_MEDIA":"","CREATOR_STUDIO_MEDIA":"","CREATOR_WEB_HANDOFF":"",
                            "CREATOR_SEMANTIC_MODEL":"fixture","CREATOR_MOTION_SELECTION":"0",
                            "CREATOR_COMMONS_LICENSE_DISCOVERY":"0"}), \
                            patch("creator_studio.engine.speak",side_effect=voice), \
                            patch("creator_studio.engine.SemanticVerifier") as model, \
                            patch("creator_studio.engine.search_stock",return_value=[]), \
                            patch("creator_studio.engine.pexels.discover",return_value=[]), \
                            patch("creator_studio.commons.discover",return_value=[]), \
                            patch("requests.get",side_effect=transport), \
                            patch.object(ref.VerifiedVideoSearch,"discover",legacy if old else original):
                            model.return_value.score.side_effect=lambda image,text: .1 if text==narration and not context_ok else .5
                            out=root/f"{i}-{label}"
                            report=render(spec,out,360)
                            run(["ffmpeg","-v","error","-i",str(out/"final.mp4"),"-f","null","-"])
                            if not old:
                                observed=[call.args[1] for call in model.return_value.score.call_args_list]
                                self.assertIn(query,observed)
                                self.assertIn(narration,observed)
                            return report
                    before=attempt("before",old=True)
                    after=attempt("after")
                    rejected=attempt("rejected",context_ok=False)
                    self.assertEqual(before["visual_sources"][0]["kind"],"original_motion_graphic")
                    self.assertEqual(after["visual_sources"][0]["kind"],"stock_footage")
                    self.assertEqual(after["visual_sources"][0]["asset_sha256"],hashlib.sha256(data).hexdigest())
                    self.assertEqual(rejected["visual_sources"][0]["kind"],"original_motion_graphic")
                    self.assertFalse(rejected["credits"])
                    frames=[]
                    for label in ("before","after"):
                        png=root/f"{i}-{label}.png"
                        run(["ffmpeg","-v","error","-ss","1","-i",str(root/f"{i}-{label}"/"final.mp4"),
                             "-frames:v","1",str(png)])
                        with Image.open(png) as frame:
                            self.assertEqual(frame.size,(640,360))
                            frames.append(frame.convert("RGB").crop((120,80,520,250)))
                    delta=sum(ImageStat.Stat(ImageChops.difference(*frames)).mean)/3
                    self.assertGreater(delta,10)
                    b, a = (item["visual_sources"][0]["duration_seconds"] for item in (before,after))
                    # Container timestamp rounding differs across muxers.\n                    # One millisecond is still much less than a 30 fps frame.\n                    self.assertAlmostEqual(b,a,delta=0.001)
                    print(subject,"routing",before["visual_sources"][0]["kind"],"->",
                          after["visual_sources"][0]["kind"],f"accepted synthetic footage 0 -> {a:.3f}s",
                          f"decoded RGB mean difference {delta:.1f}", "context-negative rejected",flush=True)


if __name__ == "__main__":
    unittest.main()
