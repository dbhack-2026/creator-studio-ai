"""Persisted unified creative direction and actual multi-clip assembly."""
import copy
import json
import os
import shutil
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from creator_studio.clips import _input, assemble_approved
from creator_studio.direction_profile import INTEGRATED
from creator_studio.engine import run, validate
from creator_studio.planner import plan_script
from creator_studio.production import produce_script, produce_plan, review_direction
from creator_studio.visual_strategy import route
from test_measured_visual_beats import speech_fixture

CASES=(
    ("Water systems","Water flows through the pipe. The two gears rotate together. When water flows in, the float rises. Pump A uses 20 watts, whereas Pump B uses 40 watts.",
     "Water flows through the pipe","landscape","animated_conditional_rise"),
    ("Railway engineering","The train moves through the station. A spoked wheel rotates in place. When the metal cools, the rod contracts. Motor A consumes 30 watts, whereas Motor B consumes 60 watts.",
     "train moves through the station","vertical","animated_conditional_contraction"),
)
FLAGS={"CREATOR_CLOUD":"0","CREATOR_MEASURED_BEATS":"0","CREATOR_QUANT_COMPARE":"0",
       "CREATOR_CAUSAL_DIRECTION":"0","CREATOR_SCHEMATIC_3D":"0",
       "CREATOR_LOCAL_MUSIC":"","CREATOR_COMMONS":"0","CREATOR_ARCHIVE":"0",
       "CREATOR_OPENVERSE":"0","CREATOR_COMMONS_VERIFIED_SEARCH":"0","CREATOR_STUDIO_MEDIA":"",
       "CREATOR_WEB_HANDOFF":"","CREATOR_MOTION_SELECTION":"0"}


class IntegratedDirectionTests(unittest.TestCase):
    def test_persisted_profile_scope_and_cache_identity(self):
        title,script,*_=CASES[0]
        with patch.dict(os.environ,FLAGS):
            p=plan_script(title,script,stock=True,direction_profile=INTEGRATED)
            self.assertEqual(validate(p),p)
            self.assertEqual(p["direction_profile"],INTEGRATED)
            self.assertTrue(p["stock"])
            self.assertEqual([route(s,stock_enabled=True,verifier_available=True,profile=INTEGRATED)[0] for s in p["scenes"]],
                             ["stock","original_graphic","original_graphic","original_graphic"])
            self.assertEqual(route(p["scenes"][2],stock_enabled=True,verifier_available=True)[0],"stock")
            baseline=copy.deepcopy(p);baseline.pop("direction_profile")
            fingerprints=lambda plan:[_input(plan,s["scene_id"],360)[1] for s in plan["scenes"]]
            a,b=fingerprints(baseline),fingerprints(p)
            self.assertEqual(a[0],b[0])
            self.assertTrue(all(x!=y for x,y in zip(a[1:],b[1:])))
            # Strict authored clips keep the same identity and use the
            # existing operator-specific renderer setting.
            strict=copy.deepcopy(p)
            strict["scenes"]=[{k:v for k,v in p["scenes"][1].items()
                               if k not in ("visual_goal","query")}]
            strict["scenes"][0]["media_strategy"]="original_graphic"
            strict=validate(strict)
            strict_old=copy.deepcopy(strict);strict_old.pop("direction_profile")
            self.assertEqual(fingerprints(strict),fingerprints(strict_old))
            # Ordinary stock has legacy composition_method=unknown. The
            # integrated execution report must expose the actual media kind.
            audit=review_direction({"direction_profile":INTEGRATED,"scenes":[p["scenes"][0]]},
                {"clips":[{"visual_source":{"kind":"stock_footage","composition_method":"unknown",
                                            "semantic_evidence":{"accepted":True}}}]})
            self.assertEqual(audit["actual_method_counts"],{"stock_footage":1})
            without_stock=plan_script(title,script,direction_profile=INTEGRATED)
            self.assertFalse(without_stock["stock"])
            for invalid in ("unknown",True,{}):
                with self.assertRaises(ValueError):
                    validate({**p,"direction_profile":invalid})
        with patch.dict(os.environ,{**FLAGS,"CREATOR_CLOUD":"1"}):
            with self.assertRaisesRegex(ValueError,"local-only"):
                validate(p)

    def test_integrated_native_unavailable_uses_explicit_2d_fallback(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            audio=root/"audio.wav"
            speech_fixture("First heat water, then steam rises.",audio)
            original_which=shutil.which
            def which(name,*a,**kw):
                return None if name=="blender" else original_which(name,*a,**kw)
            def speech(text,path,*a,**kw):
                shutil.copyfile(audio,path)
                return []
            with patch.dict(os.environ,FLAGS),patch("creator_studio.engine.speak",speech), \
                 patch("creator_studio.studio_schematic.shutil.which",side_effect=which):
                r=produce_script("Wheel","A spoked wheel rotates in place.",root/"work",direction_profile=INTEGRATED)
                self.assertEqual(r["status"],"preview_ready")
                shot=r["preview"]["clips"][0]["visual_source"]
                self.assertEqual(shot["schematic_render_requested"],"studio_3d")
                self.assertEqual(shot["schematic_render_actual"],"diagram_2d")
                self.assertEqual(shot["schematic_render_reason"],"blender_unavailable")
                self.assertEqual(r["direction_review"]["scenes"][0]["status"],"fallback_review")
                self.assertEqual(r["direction_review"]["actual_method_counts"],{"schematic_rotation":1})
                self.assertFalse(r["preview"]["editorially_verified"])

    def test_actual_complete_mixed_videos_and_cache_reuse(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);assets=root/"assets";assets.mkdir()
            source=root/"audio.wav"
            # Reuse the existing controlled PCM fixture. The adapter below
            # returns exact existing slices to test the measured-clause path.
            speech_fixture("First heat water, then steam rises.",source)
            with wave.open(str(source),"rb") as wav:
                params=wav.getparams();pcm=wav.readframes(wav.getnframes())
            split=3*params.framerate*2
            def speech(text,path,*a,**kw):
                if text.endswith(","):
                    data=pcm[:split]
                elif text.casefold().startswith(("the float rises","the rod contracts","whereas")):
                    data=pcm[split:]
                else:
                    data=pcm
                with wave.open(str(path),"wb") as wav:
                    wav.setparams(params);wav.writeframes(data)
                return []
            native_available=bool(shutil.which("blender"))
            for i,(title,script,query,fmt,conditional) in enumerate(CASES):
                fixture=assets/f"clip{i}.mp4"
                size="640x360" if fmt=="landscape" else "360x640"
                # Existing synthetic video test pattern, not real-world footage.
                run(["ffmpeg","-v","error","-f","lavfi","-i",f"testsrc2=s={size}:r=30",
                     "-t","5","-c:v","libx264","-threads","1",str(fixture)])
                (assets/"manifest.json").write_text(json.dumps([{"file":fixture.name,
                    "source":f"fixture:{i}","photographer":"controlled test fixture",
                    "license":"CC0","tags":query,"subject":query}]))
                work=root/f"work{i}"
                env={**FLAGS,"CREATOR_LOCAL_MEDIA":str(assets),"CREATOR_SEMANTIC_MODEL":"fixture"}
                with patch.dict(os.environ,env),patch("creator_studio.engine.speak",speech), \
                     patch("creator_studio.engine.SemanticVerifier"), \
                     patch("creator_studio.engine.assess_editorial_clip",return_value={"accepted":True}), \
                     patch("creator_studio.engine.search_stock",return_value=[]) as search, \
                     patch("creator_studio.engine.pexels.discover",return_value=[]):
                    report=produce_script(title,script,work,stock=True,format=fmt,direction_profile=INTEGRATED)
                    self.assertEqual(report["status"],"preview_ready")
                    self.assertEqual(report["new_renders"],4)
                    p=json.loads((work/"production-plan.json").read_text())
                    self.assertEqual(p["direction_profile"],INTEGRATED)
                    self.assertEqual(" ".join(s["narration"] for s in p["scenes"]),script)
                    preview=report["preview"]
                    self.assertEqual(preview["caption_audit"]["status"],"measured")
                    self.assertFalse(preview["editorially_verified"])
                    self.assertEqual(preview["review_status"],"draft_not_approved")
                    sources=[r["visual_source"] for r in preview["clips"]]
                    self.assertEqual(sources[0]["kind"],"stock_footage")
                    self.assertEqual(sources[0]["semantic_evidence"]["accepted"],True)
                    self.assertEqual(sources[1]["schematic_render_requested"],"studio_3d")
                    if native_available:
                        self.assertEqual(sources[1]["schematic_render_actual"],"studio_3d",sources[1])
                    else:
                        self.assertEqual(sources[1]["schematic_render_actual"],"diagram_2d")
                    self.assertEqual(sources[2]["composition_method"],conditional)
                    self.assertEqual(sources[3]["composition_method"],"animated_quantitative_comparison")
                    self.assertTrue(all(s.get("stock_candidates_considered")==0 for s in sources[1:]))
                    self.assertTrue(all(s["speech_beat_evidence"]["method"]=="measured_independent_clause_pcm" for s in sources[2:]))
                    self.assertEqual(sources[2]["causal_direction"]["timing"]["starts_seconds"],[0.,3.])
                    self.assertEqual(sources[3]["quantitative_direction"]["timing"]["starts_seconds"],[0.,3.])
                    self.assertEqual([len(r["credits"]) for r in preview["clips"]],[1,0,0,0])
                    review=report["direction_review"]
                    self.assertEqual(review["actual_method_counts"].get("stock_footage"),1)
                    self.assertTrue(review["requires_editorial_review"])
                    self.assertFalse(review["professional_quality_verified"])
                    self.assertEqual([r["status"] for r in review["scenes"]],
                                     ["admitted_moving_media","planned_treatment_rendered" if native_available else "fallback_review",
                                      "planned_treatment_rendered","planned_treatment_rendered"])
                    video=work/report["preview_path"]
                    run(["ffmpeg","-v","error","-xerror","-i",str(video),"-f","null","-"])
                    self.assertAlmostEqual(preview["quality"]["duration"],sum(c["duration_seconds"] for c in preview["clips"]),delta=.20)
                    self.assertFalse(list(work.rglob("approval.json")))
                    with self.assertRaisesRegex(ValueError,"not approved"):
                        assemble_approved(p,work,report["selected_versions"])
                    before=search.call_count
                    again=produce_plan(p,work)
                    self.assertEqual(again["new_renders"],0)
                    self.assertEqual(again["selected_versions"],report["selected_versions"])
                    self.assertEqual(search.call_count,before)
                    self.assertEqual(again["direction_review"],review)
                    print(title, "duration",round(preview["quality"]["duration"],3),
                          "directions",review["actual_method_counts"],flush=True)
