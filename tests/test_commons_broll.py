"""Provider replay and actual distinct-source output; no live footage claims."""
import copy
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from creator_studio import commons_reference as ref
from creator_studio.clips import assemble_preview, render_clip
from creator_studio.engine import run
from creator_studio.web_handoff import shot_key
from test_broll import pixel
from test_detail_cut import speech, project, audio_hash
from test_structured_footage import page_for, response, Response


class CommonsBrollTests(unittest.TestCase):
    def test_shared_reservations_and_exclusions(self):
        search=ref.VerifiedVideoSearch()
        page=page_for("rotor close view",b"fixture","rotor turns")
        excluded=page["imageinfo"][0]["descriptionurl"]
        good=page_for("rotor other view",b"second","rotor turns")
        search.remaining=2
        search._primary=("keep",True)
        with patch("requests.get",return_value=response([page,good])) as get:
            self.assertEqual(search.discover_secondary("rotor turns","detail clause",subject="rotor",
                action="turns",future_shots=2,excluded_sources={excluded}),[])
            get.assert_not_called()
            matches=search.discover_secondary("rotor turns","detail clause",subject="rotor",
                action="turns",future_shots=1,excluded_sources={excluded})
            self.assertEqual(len(matches),1)
            self.assertEqual(matches[0]["title"],good["title"])
            self.assertEqual(search.remaining,1)
            self.assertEqual(search.remaining_bytes,ref.MAX_BYTES-len(b"second"))
            self.assertEqual(search._primary,("keep",True))
            self.assertEqual(matches[0]["shot_key"],shot_key("rotor turns","detail clause"))
            self.assertEqual(get.call_count,1)
            self.assertFalse(get.call_args.kwargs["allow_redirects"])

    def test_actual_provider_broll_before_after_and_rejection(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            for name,color,secs in (("primary","red",8),("detail","blue",4)):
                run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=s=1280x720:r=30",
                     "-vf",f"drawbox=x=440:y=180:w=400:h=220:color={color}:t=fill",
                     "-t",str(secs),"-c:v","libx264","-threads","1",str(root/f"{name}.mp4")])
            primary=(root/"primary.mp4").read_bytes()
            secondary=(root/"detail.mp4").read_bytes()
            env={"CREATOR_CLOUD":"0","CREATOR_LOCAL_MEDIA":"","CREATOR_STUDIO_MEDIA":"",
                 "CREATOR_COMMONS":"1","CREATOR_COMMONS_VERIFIED_SEARCH":"1","CREATOR_ARCHIVE":"0",
                 "CREATOR_OPENVERSE":"0","CREATOR_SEMANTIC_MODEL":"fixture","CREATOR_LOCAL_MUSIC":"",
                 "CREATOR_MOTION_SELECTION":"0","CREATOR_WEB_HANDOFF":"","CREATOR_LOCAL_BROLL":"0",
                 "CREATOR_COMMONS_LICENSE_DISCOVERY":"0"}
            for topic in ("rotor","glacier"):
                with self.subTest(topic=topic):
                    spec=project(topic)
                    a=page_for(topic+" inspect context",primary,topic+" context")
                    b=page_for(topic+" highlights detail",secondary,topic+" detail")
                    restricted=page_for(topic+" restricted",secondary,topic)
                    restricted["imageinfo"][0]["extmetadata"]["Restrictions"]["value"]="restricted"
                    work=root/topic
                    outputs=[]
                    for mode in ("baseline","accepted","bad_checksum","rejected"):
                        calls=[];downloads=[]
                        candidate=copy.deepcopy(b)
                        if mode=="bad_checksum":
                            candidate["imageinfo"][0]["sha1"]="0"*40
                        def transport(address,**kwargs):
                            if address==ref.API:
                                calls.append(kwargs["params"]["gsrsearch"])
                                return response([a] if len(calls)==1 else [a,restricted,candidate])
                            if address==a["imageinfo"][0]["url"]:
                                downloads.append(address);return Response(primary,"video/mp4")
                            if address==b["imageinfo"][0]["url"]:
                                downloads.append(address);return Response(secondary,"video/mp4")
                            raise AssertionError("Unexpected network request")
                        def score(frames,query,narration,verifier):
                            return {"accepted":mode!="rejected" or "wide view" in narration}
                        with patch.dict(os.environ,{**env,"CREATOR_COMMONS_BROLL":"0" if mode=="baseline" else "1"}), \
                             patch("creator_studio.engine.speak",speech),patch("creator_studio.engine.SemanticVerifier"), \
                             patch("creator_studio.engine.search_stock",return_value=[]), \
                             patch("creator_studio.engine.pexels.discover",return_value=[]), \
                             patch("creator_studio.commons.discover",return_value=[]), \
                             patch("creator_studio.engine.assess_editorial_clip",side_effect=score), \
                             patch("requests.get",side_effect=transport):
                            rec=render_clip(spec,work,"shot")
                        src=rec["visual_source"]
                        self.assertEqual(src["asset_provider"],"commons")
                        self.assertEqual(len(calls),1 if mode=="baseline" else 2)
                        self.assertEqual(len(downloads),1 if mode=="baseline" else 2)
                        if mode!="baseline":
                            self.assertNotEqual(calls[0],calls[1])
                        self.assertEqual(len(rec["credits"]),2 if mode=="accepted" else 1)
                        if mode=="accepted":
                            detail=src["internal_edit"]["secondary_asset"]
                            self.assertEqual(detail["asset_provider"],"commons")
                            self.assertEqual(detail["provider_sha1"],hashlib.sha1(secondary).hexdigest())
                            self.assertEqual(detail["asset_sha256"],hashlib.sha256(secondary).hexdigest())
                            self.assertEqual(detail["shot_key"],shot_key(topic+" inspect context","a close-up highlights the detail."))
                            self.assertEqual(src["internal_edit"]["video_timing"]["frames"],210)
                        else:
                            self.assertNotIn("secondary_asset_identity",src)
                        out=assemble_preview(spec,work,{"shot":rec["version"]})
                        self.assertFalse(out["editorially_verified"])
                        path=work/"previews"/out["export_id"]/out["video"]
                        run(["ffmpeg","-v","error","-xerror","-i",str(path),"-f","null","-"])
                        first,last=pixel(path,2.5),pixel(path,4.5)
                        print(topic,mode,"RGB",first,last,"searches",len(calls),"downloads",len(downloads),flush=True)
                        self.assertGreater(first[0],180)
                        if mode=="accepted":
                            self.assertGreater(last[2],180)
                            self.assertLess(last[0],70)
                        else:
                            self.assertGreater(last[0],180)
                        outputs.append(path)
                    for path in outputs[1:]:
                        self.assertEqual(audio_hash(path),audio_hash(outputs[0]))
                        self.assertEqual(path.with_name("captions.srt").read_bytes(),outputs[0].with_name("captions.srt").read_bytes())
                    self.assertFalse(list(work.rglob("broll-*.mp4")))

    def test_secondary_byte_reservation_preserves_future_primary(self):
        big=page_for("rotor big detail",b"123456","rotor turns")
        small=page_for("rotor small detail",b"1234","rotor turns")
        search=ref.VerifiedVideoSearch()
        search.remaining_bytes=10
        with patch("requests.get",return_value=response([big,small])) as get:
            got=search.discover_secondary("rotor turns","detail clause",subject="rotor",
                action="turns",future_shots=1)
        self.assertEqual([x["title"] for x in got],[small["title"]])
        self.assertEqual(search.remaining_bytes,6)
        self.assertEqual(get.call_count,1)
        big["imageinfo"][0]["size"]=ref.VerifiedVideoSearch.MAX_SECONDARY_BYTES+1
        search=ref.VerifiedVideoSearch()
        with patch("requests.get",return_value=response([big,small])):
            got=search.discover_secondary("rotor turns","detail clause",subject="rotor",action="turns")
        self.assertEqual([x["title"] for x in got],[small["title"]])
        self.assertEqual(search.remaining_bytes,ref.MAX_BYTES-4)
