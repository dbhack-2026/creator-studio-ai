"""Actual assembly with distinct local fixture sources and bounded retries."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from creator_studio.clips import approve_clip, clip_status
from creator_studio.engine import run
from creator_studio.production import produce_plan


def voice(text, path, *args, **kwargs):
    run(["ffmpeg","-v","error","-y","-f","lavfi","-i",
         "sine=frequency=600:duration=2.2","-ar","24000",str(path)])


def plan(title):
    return {"schema_version":1,"title":title,"format":"landscape","stock":True,
            "scenes":[{"scene_id":f"shot-{i}","subject":title,"action":"moves","setting":"outdoors",
                       "narration":n,"media_strategy":"stock"} for i,n in enumerate(
                           (f"{title} moves outdoors today.",f"Watch the {title} move outdoors."))]}


class AssetContinuityTests(unittest.TestCase):
    def test_actual_assembly_and_cached_replacement(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            assets=root/"assets"
            assets.mkdir()
            for name, pattern in (("a","smptebars"),("b","testsrc2")):
                run(["ffmpeg","-v","error","-f","lavfi","-i",f"{pattern}=size=640x360:rate=30",
                     "-t","3","-c:v","libx264","-threads","1",str(assets/f"{name}.mp4")])
            entries=[{"file":f"{n}.mp4","source":f"fixture:{n}","photographer":"test fixture",
                      "license":"original","tags":"train glacier moves outdoors"} for n in ("a","b")]
            manifest=assets/"manifest.json"
            env={"CREATOR_CLOUD":"0","CREATOR_LOCAL_MEDIA":str(assets),"CREATOR_STUDIO_MEDIA":"",
                 "CREATOR_COMMONS":"0","CREATOR_ARCHIVE":"0","CREATOR_OPENVERSE":"0",
                 "CREATOR_SEMANTIC_MODEL":"","CREATOR_LOCAL_MUSIC":"","CREATOR_MOTION_SELECTION":"0",
                 "CREATOR_WEB_HANDOFF":""}
            with patch.dict(os.environ,env),patch("creator_studio.engine.speak",voice), \
                 patch("creator_studio.engine.search_stock",return_value=[]), \
                 patch("creator_studio.engine.pexels.discover",return_value=[]):
                for title in ("train","glacier"):
                    with self.subTest(title=title):
                        manifest.write_text(json.dumps(entries))
                        project=plan(title)
                        work=root/title
                        with patch("creator_studio.production._diversify",side_effect=lambda p,r,s,report,u,res: report):
                            before=produce_plan(project,work)
                        self.assertEqual(before["status"],"preview_ready")
                        self.assertEqual([c["visual_source"]["asset_identity"] for c in before["preview"]["clips"]],
                                         ["fixture:a","fixture:a"])
                        after=produce_plan(project,work)
                        self.assertEqual(after["status"],"preview_ready")
                        self.assertEqual(after["new_renders"],1)
                        self.assertEqual(after["selected_versions"]["shot-0"],before["selected_versions"]["shot-0"])
                        self.assertEqual([c["visual_source"]["asset_identity"] for c in after["preview"]["clips"]],
                                         ["fixture:a","fixture:b"])
                        self.assertEqual(after["scene_reports"]["shot-1"]["asset_continuity"],"distinct_rendered_source")
                        b=before["preview"]["duplicate_review"]["repeat_candidate_count"]
                        a=after["preview"]["duplicate_review"]["repeat_candidate_count"]
                        print(title,"decoded duplicate pairs",b,"->",a,flush=True)
                        self.assertEqual((b,a),(1,0))
                        self.assertFalse(after["editorially_verified"])
                        self.assertEqual((work/before["preview_path"]).with_name("captions.srt").read_bytes(),
                                         (work/after["preview_path"]).with_name("captions.srt").read_bytes())
                        run(["ffmpeg","-v","error","-xerror","-i",str(work/after["preview_path"]),"-f","null","-"])
                        again=produce_plan(project,work)
                        self.assertEqual(again["new_renders"],0)
                        self.assertEqual(again["selected_versions"],after["selected_versions"])
                        self.assertEqual(len(clip_status(project,work)["shot-1"]),2)
                        # Operator approval outranks diversity.
                        approve_clip(work,"shot-1",before["selected_versions"]["shot-1"])
                        approved=produce_plan(project,work)
                        self.assertEqual(approved["selected_versions"],before["selected_versions"])
                        self.assertEqual(approved["new_renders"],0)
                        self.assertEqual(approved["scene_reports"]["shot-1"]["asset_continuity"],"approved_repeat_preserved")
                # With no alternate, retain the valid original; no retry loop.
                manifest.write_text(json.dumps(entries[:1]))
                project=plan("train")
                work=root/"exhausted"
                first=produce_plan(project,work)
                self.assertEqual(first["status"],"preview_ready")
                self.assertEqual(first["new_renders"],3)
                self.assertEqual(first["scene_reports"]["shot-1"]["asset_continuity"],"repeat_retained")
                again=produce_plan(project,work)
                self.assertEqual(again["new_renders"],0)
                self.assertEqual(again["selected_versions"],first["selected_versions"])

    def test_verified_source_is_not_replaced_by_unverified_cached_source(self):
        from creator_studio.production import _diversify
        old={"visual_source":{"asset_identity":"a","kind":"stock_footage",
                              "semantic_evidence":{"accepted":True}}}
        alt={"version":"b","matches_plan":True,"media_request_fulfilled":True,
             "asset_exclusions":["a"],
             "visual_source":{"asset_identity":"b","kind":"stock_footage"}}
        report={"selected_version":"a","approved":False,"new_renders":0,"reviews":[]}
        with patch("creator_studio.production._checked",return_value=(None,old)), \
             patch("creator_studio.production.clip_status",return_value={"shot":[alt]}), \
             patch("creator_studio.production.evaluate_clip") as evaluate, \
             patch("creator_studio.production.render_clip") as render:
            result=_diversify({},Path("."),"shot",report,{"a"},360)
            self.assertEqual(result["selected_version"],"a")
            self.assertEqual(result["asset_continuity"],"repeat_retained")
            evaluate.assert_not_called()
            render.assert_not_called()
