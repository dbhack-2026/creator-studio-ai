"""Studio 3D is an opt-in abstract fallback, not certified subject footage."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from creator_studio.engine import render, run, validate
from creator_studio.studio_schematic import render_studio
from creator_studio.planner import plan_script
from test_schematic_motion import CASES, project


class StudioSchematicTests(unittest.TestCase):
    def plan(self, case=CASES[0]):
        plan=project(case)
        plan["scenes"][0]["graphic"]["render_style"]="studio_3d"
        return plan

    def test_contract(self):
        p=self.plan()
        self.assertEqual(validate(validate(p)),validate(p))
        for bad in ("user_script", None, {}):
            p=self.plan()
            p["scenes"][0]["graphic"]["render_style"]=bad
            with self.assertRaises(ValueError):
                validate(p)
        p=self.plan()
        del p["scenes"][0]["graphic"]["motion"]
        with self.assertRaises(ValueError):
            validate(p)

    def test_planner_opt_in_on_explicit_chronology_only(self):
        with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"1"}):
            plan=plan_script("Water cycle","First water evaporates, then clouds form.")
            self.assertEqual(plan["scenes"][0]["graphic"]["render_style"],"studio_3d")
            plan=plan_script("A turning point","The announcement turns the discussion around.")
            self.assertNotIn("render_style",plan["scenes"][0]["graphic"])
        with patch.dict(os.environ,{"CREATOR_CLOUD":"1","CREATOR_SCHEMATIC_3D":"1"}):
            plan=plan_script("Water cycle","First water evaporates, then clouds form.")
            self.assertNotIn("render_style",plan["scenes"][0]["graphic"])

    def test_disabled_cloud_and_failed_worker(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"shot.mp4"
            args=(path,["turns","movement"],[0,1],"rotation",(640,360),None,3,None,None)
            with patch.dict(os.environ,{"CREATOR_CLOUD":"1","CREATOR_SCHEMATIC_3D":"1"}), \
                    patch("creator_studio.studio_schematic.shutil.which") as which:
                self.assertEqual(render_studio(*args),(None,"studio_disabled"))
                which.assert_not_called()
            with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"1"}), \
                    patch("creator_studio.studio_schematic.shutil.which",return_value=None):
                self.assertEqual(render_studio(*args),(None,"blender_unavailable"))
            with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"1"}), \
                    patch("creator_studio.studio_schematic.shutil.which",return_value="/blender"):
                def fail(*a,**kw):
                    raise RuntimeError("worker failed")
                self.assertEqual(render_studio(*args[:7],fail,None),(None,"studio_render_failed"))
                self.assertEqual(render_studio(*args[:6],7,fail,None),(None,"studio_duration_outside_budget"))
            self.assertEqual(list(Path(d).iterdir()),[])

    def test_fallback_manifest_on_disabled_renderer(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{"CREATOR_SCHEMATIC_3D":"0"}):
            folder=Path(d)/"video"
            report=render(self.plan(),folder,360)
            shot=report["visual_sources"][0]
            self.assertEqual(shot["schematic_render_requested"],"studio_3d")
            self.assertEqual(shot["schematic_render_actual"],"diagram_2d")
            self.assertEqual(shot["schematic_render_reason"],"studio_disabled")
            self.assertFalse(shot["subject_motion_verified"])
            run(["ffmpeg","-v","error","-i",str(folder/"final.mp4"),"-f","null","-"])

    @unittest.skipUnless(os.getenv("CREATOR_TEST_NATIVE_3D")=="1","optional CPU Blender acceptance test")
    def test_native_actual_exports(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,
                {"CREATOR_SCHEMATIC_3D":"1","CREATOR_CLOUD":"0"}):
            for i,case in enumerate(CASES):
                with self.subTest(motion=case[-1]):
                    folder=Path(d)/str(i)
                    report=render(self.plan(case),folder,360)
                    shot=report["visual_sources"][0]
                    self.assertEqual(shot["composition_method"],"schematic_3d_"+case[-1])
                    self.assertEqual(shot["schematic_render_actual"],"studio_3d")
                    self.assertFalse(shot["subject_motion_verified"])
                    self.assertFalse(shot["editorial_quality_verified"])
                    self.assertFalse(report["credits"])
                    run(["ffmpeg","-v","error","-i",str(folder/"final.mp4"),"-f","null","-"])
                    self.assertFalse(list(folder.glob("studio-schematic-*")))


class DirectedStudioTests(unittest.TestCase):
    def test_compatible_model_and_camera_round_trip(self):
        from creator_studio.studio_schematic import STUDIO_MODELS, native_profile
        for case,model in zip(CASES,("gear_pair","transport_channel","layer_stack")):
            p=project(case)
            g=p["scenes"][0]["graphic"]
            g.update(render_style="studio_3d",studio_model=model,studio_camera="arc")
            self.assertEqual(validate(validate(p)),validate(p))
            self.assertEqual(STUDIO_MODELS[model],case[-1])
            for field,bad in (("studio_model","user_script"),("studio_model",{}),
                              ("studio_camera","arbitrary camera"),("studio_camera",None)):
                old=g[field];g[field]=bad
                with self.assertRaises(ValueError):
                    validate(p)
                g[field]=old
            # Multiple allowlisted models can express the same motion.
            # Verify all genuinely incompatible options, not merely a new name.
            for other, motion in STUDIO_MODELS.items():
                if motion != case[-1]:
                    g["studio_model"]=other
                    with self.assertRaises(ValueError):
                        validate(p)
            if case[-1]=="rotation":
                for other in ("spoked_wheel","turbine_rotor"):
                    g["studio_model"]=other
                    self.assertEqual(validate(p)["scenes"][0]["graphic"]["studio_model"],other)
        for secs in (1,2.4,3.4,4,4.01,5.5,6):
            fps,frames,size=native_profile(secs,True)
            self.assertTrue(8<=fps<=12)
            self.assertLessEqual(frames,48)
            self.assertEqual(size,480)
        self.assertEqual(native_profile(3.4,False),(8,28,420))

    def test_transport_planning_requires_explicit_action_and_chronology(self):
        with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"1"}):
            p=plan_script("Network transfer","First the packet moves through a channel, then it arrives at its destination.")
            g=p["scenes"][0]["graphic"]
            self.assertEqual(g["studio_model"],"transport_channel")
            self.assertEqual(g["studio_camera"],"story_reveal")
            p=plan_script("Water cycle","First water evaporates, then clouds form.")
            self.assertNotIn("studio_model",p["scenes"][0]["graphic"])
            p=plan_script("Transport","A packet moves through a channel.")
            self.assertNotIn("studio_model",p["scenes"][0]["graphic"])

    def test_disabled_directed_render_reports_actual_fallback(self):
        p=project(CASES[0])
        p["scenes"][0]["graphic"].update(render_style="studio_3d",studio_model="gear_pair",studio_camera="arc")
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"CREATOR_SCHEMATIC_3D":"0"}):
            folder=Path(tmp)/"video"
            from creator_studio.clips import render_clip
            record=render_clip(p,folder,"shot-01",360)
            shot=record["visual_source"]
            self.assertIn("studio_direction_not_rendered",[i["code"] for i in record["evaluation"]["issues"]])
            self.assertEqual(shot["schematic_model_requested"],"gear_pair")
            self.assertIsNone(shot["schematic_model_actual"])
            self.assertIsNone(shot["schematic_camera_actual"])
            self.assertEqual(shot["composition_id"],"graphic:schematic_rotation")
            self.assertNotIn("schematic_native_fps",shot)
            video=folder/"clips"/"shot-01"/record["version"]/"final.mp4"
            run(["ffmpeg","-v","error","-i",str(video),"-f","null","-"])

    def test_studio_availability_invalidates_only_studio_clip_identity(self):
        from creator_studio.clips import _input
        regular=project(CASES[0])
        studio=project(CASES[0])
        studio["scenes"][0]["graphic"].update(render_style="studio_3d",studio_model="gear_pair")
        with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"0"}):
            old_regular=_input(regular,"shot-01",360)[1]
            old_studio=_input(studio,"shot-01",360)[1]
        with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"1"}), \
                patch("creator_studio.clips.shutil.which",return_value="/blender"):
            self.assertEqual(_input(regular,"shot-01",360)[1],old_regular)
            self.assertNotEqual(_input(studio,"shot-01",360)[1],old_studio)
        with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"1"}), \
                patch("creator_studio.clips.shutil.which",return_value=None):
            self.assertEqual(_input(studio,"shot-01",360)[1],old_studio)

    @unittest.skipUnless(os.getenv("CREATOR_TEST_NATIVE_3D")=="1","optional directed CPU Blender acceptance test")
    def test_directed_clips_assemble_and_reuse(self):
        from creator_studio.production import produce_plan
        p={"schema_version":1,"title":"Inside a conveyor mechanism","format":"vertical","stock":False,
           "scenes":[
            {"scene_id":"drive","subject":"gear pair","action":"rotates","setting":"conveyor mechanism",
             "narration":"The input gear turns, and the output gear rotates.","visual_goal":"show_action",
             "media_strategy":"adaptive","graphic":{"layout":"sequence","labels":["input gear turns","output gear rotates"],
               "motion":"rotation","render_style":"studio_3d","studio_model":"gear_pair","studio_camera":"arc","studio_look":"cinematic"}},
            {"scene_id":"transfer","subject":"cargo","action":"moves","setting":"conveyor channel",
             "narration":"First cargo enters, then moves through the channel.","visual_goal":"explain_process",
             "media_strategy":"adaptive","graphic":{"layout":"sequence","labels":["cargo enters","moves through the channel"],
               "motion":"stage_progression","render_style":"studio_3d","studio_model":"transport_channel","studio_camera":"fixed","studio_look":"cinematic"}}]}
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,
                {"CREATOR_SCHEMATIC_3D":"1","CREATOR_CLOUD":"0"}):
            root=Path(d)
            report=produce_plan(p,root)
            self.assertEqual(report["status"],"preview_ready")
            self.assertEqual(report["new_renders"],2)
            self.assertEqual(report["preview"]["review_status"],"draft_not_approved")
            self.assertEqual(report["preview"]["studio_look_review"]["status"],"matching_presets")
            self.assertFalse(report["preview"]["studio_look_review"]["visual_continuity_verified"])
            for clip,model in zip(report["preview"]["clips"],("gear_pair","transport_channel")):
                source=clip["visual_source"]
                self.assertEqual(source["schematic_model_actual"],model)
                self.assertEqual(source["schematic_look_actual"],"cinematic")
                self.assertEqual(source["schematic_sample_limit"],24)
                self.assertTrue(source["composition_id"].endswith(":"+model))
                self.assertFalse(source["subject_motion_verified"])
                self.assertFalse(clip["approved"])
                self.assertLessEqual(source["schematic_native_frames"],48)
            run(["ffmpeg","-v","error","-i",str(root/report["preview_path"]),"-f","null","-"])
            second=produce_plan(p,root)
            self.assertEqual(second["new_renders"],0)
            self.assertEqual(second["selected_versions"],report["selected_versions"])


class CinematicStudioTests(unittest.TestCase):
    def test_look_validation_and_fingerprint_isolation(self):
        from creator_studio.clips import _input
        p=project(CASES[0])
        g=p["scenes"][0]["graphic"]
        g.update(render_style="studio_3d",studio_model="gear_pair")
        classic=_input(p,"shot-01",360)[1]
        g["studio_look"]="cinematic"
        self.assertEqual(validate(validate(p)),validate(p))
        self.assertNotEqual(_input(p,"shot-01",360)[1],classic)
        for bad in ("arbitrary",None,{}):
            g["studio_look"]=bad
            with self.assertRaises(ValueError):
                validate(p)
        g["studio_look"]="cinematic"
        del g["render_style"]
        with self.assertRaises(ValueError):
            validate(p)

    def test_planner_coherent_opt_in_look(self):
        with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"1"}):
            p=plan_script("Process","First cargo enters, then it moves through a channel. First the gate opens, then the cargo exits.")
            self.assertEqual([s["graphic"].get("studio_look") for s in p["scenes"]],["cinematic","cinematic"])
        with patch.dict(os.environ,{"CREATOR_CLOUD":"1","CREATOR_SCHEMATIC_3D":"1"}):
            p=plan_script("Process","First cargo enters, then it moves through a channel.")
            self.assertNotIn("studio_look",p["scenes"][0]["graphic"])

    def test_fallback_does_not_claim_cinematic_look(self):
        p=project(CASES[0])
        p["scenes"][0]["graphic"].update(render_style="studio_3d",studio_model="gear_pair",studio_look="cinematic")
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"CREATOR_SCHEMATIC_3D":"0"}):
            folder=Path(tmp)/"video"
            shot=render(p,folder,360)["visual_sources"][0]
            self.assertEqual(shot["schematic_look_requested"],"cinematic")
            self.assertIsNone(shot["schematic_look_actual"])
            self.assertNotIn("schematic_sample_limit",shot)
            self.assertFalse(shot["subject_motion_verified"])
            run(["ffmpeg","-v","error","-i",str(folder/"final.mp4"),"-f","null","-"])

    def test_backdrop_deterministic_bounded(self):
        from creator_studio.studio_schematic import cinematic_backdrop
        for size in ((360,640),(640,360)):
            a,b=cinematic_backdrop(size),cinematic_backdrop(size)
            self.assertEqual(a.size,size)
            self.assertEqual(a.tobytes(),b.tobytes())
            self.assertGreater(sum(a.getpixel((size[0]//2,size[1]//3))),
                               sum(a.getpixel((0,size[1]-1))))


    def test_studio_look_review_is_metadata_only(self):
        from creator_studio.studio_schematic import review_studio_look
        look=lambda name: dict(schematic_render_requested="studio_3d",
            schematic_render_actual="studio_3d",schematic_look_requested=name,schematic_look_actual=name)
        self.assertEqual(review_studio_look([{}])["status"],"not_applicable")
        report=review_studio_look([look("cinematic"),look("cinematic"),{}])
        self.assertEqual(report["status"],"matching_presets")
        self.assertEqual(report["other_shots"],1)
        self.assertFalse(report["visual_continuity_verified"])
        self.assertEqual(review_studio_look([look("cinematic"),look("classic")])["status"],"mixed_presets")
        fallback={**look("cinematic"),"schematic_render_actual":"diagram_2d","schematic_look_actual":None}
        report=review_studio_look([look("cinematic"),fallback])
        self.assertEqual(report["status"],"review_required")
        self.assertEqual(report["missing_or_mismatched"],1)


class NetworkRelayStudioTests(unittest.TestCase):
    def test_network_contract_and_caption_only_identity(self):
        from creator_studio.clips import _input
        p=project(CASES[1])
        g=p["scenes"][0]["graphic"]
        g.update(render_style="studio_3d",studio_model="network_relay")
        orig=_input(p,"shot-01",360)[1]
        g["studio_annotation"]="captions_only"
        self.assertEqual(validate(validate(p)),validate(p))
        self.assertNotEqual(_input(p,"shot-01",360)[1],orig)
        for bad in ("arbitrary",None,{}):
            g["studio_annotation"]=bad
            with self.assertRaises(ValueError):
                validate(p)
        g["studio_annotation"]="captions_only"
        g["motion"]="rotation"
        with self.assertRaises(ValueError):
            validate(p)

    def test_planner_only_selects_explicit_network_transfer(self):
        with patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"1"}):
            p=plan_script("Network","First the packet enters the network, then the router forwards data.")
            g=p["scenes"][0]["graphic"]
            self.assertEqual(g["studio_model"],"network_relay")
            self.assertEqual(g["studio_annotation"],"captions_only")
            for script in ("First data is stored in a network, then it is archived.",
                           "First cargo enters, then it moves through the channel."):
                p=plan_script("Process",script)
                self.assertNotEqual(p["scenes"][0]["graphic"].get("studio_model"),"network_relay")
        with patch.dict(os.environ,{"CREATOR_CLOUD":"1","CREATOR_SCHEMATIC_3D":"1"}):
            p=plan_script("Network","First the packet enters the network, then the router forwards data.")
            self.assertNotIn("studio_model",p["scenes"][0]["graphic"])

    def test_fallback_does_not_claim_requested_network_or_annotation(self):
        p=project(CASES[1])
        p["scenes"][0]["graphic"].update(render_style="studio_3d",studio_model="network_relay",
                                         studio_annotation="captions_only")
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"CREATOR_SCHEMATIC_3D":"0"}):
            folder=Path(tmp)/"video"
            shot=render(p,folder,360)["visual_sources"][0]
            self.assertEqual(shot["schematic_model_requested"],"network_relay")
            self.assertEqual(shot["schematic_annotation_requested"],"captions_only")
            self.assertIsNone(shot["schematic_model_actual"])
            self.assertIsNone(shot["schematic_annotation_actual"])
            self.assertFalse(shot["subject_motion_verified"])
            run(["ffmpeg","-v","error","-i",str(folder/"final.mp4"),"-f","null","-"])

    @unittest.skipUnless(os.getenv("CREATOR_TEST_NATIVE_3D")=="1","optional native network acceptance")
    def test_decoded_three_stage_network(self):
        p={"schema_version":1,"title":"Packet relay","format":"vertical","stock":False,
           "scenes":[{"scene_id":"relay","subject":"packet","action":"moves through network","setting":"network relay",
             "narration":"First the packet enters, then the router forwards it, finally the receiver accepts it.",
             "media_strategy":"adaptive","visual_goal":"explain_process",
             "graphic":{"layout":"sequence","labels":["packet enters","router forwards it","receiver accepts it"],
                "motion":"stage_progression","render_style":"studio_3d","studio_model":"network_relay",
                "studio_look":"cinematic","studio_camera":"arc","studio_annotation":"captions_only"}}]}
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"1"}):
            folder=Path(d)/"video"
            report=render(p,folder,360)
            shot=report["visual_sources"][0]
            self.assertEqual(shot["schematic_model_actual"],"network_relay")
            self.assertEqual(shot["schematic_annotation_actual"],"captions_only")
            self.assertLessEqual(shot["schematic_native_frames"],48)
            self.assertFalse(shot["subject_motion_verified"])
            self.assertFalse(shot["editorial_quality_verified"])
            self.assertTrue((folder/"captions.srt").read_text().strip())
            run(["ffmpeg","-v","error","-xerror","-i",str(folder/"final.mp4"),"-f","null","-"])
            # Measure a distinct amber marker in the decoded object region,
            # not subtitle changes. This verifies screen displacement only.
            from PIL import Image
            xs=[]
            for k,fraction in enumerate((.12,.93)):
                frame=folder/f"marker-{k}.png"
                run(["ffmpeg","-v","error","-ss",str(shot["duration_seconds"]*fraction),
                     "-i",str(folder/"final.mp4"),"-frames:v","1",str(frame)])
                with Image.open(frame) as image:
                    im=image.convert("RGB")
                    w,h=im.size
                    px=im.load()
                    amber=[]
                    for y in range(int(h*.68)):
                        for x in range(w):
                            r,g,b=px[x,y]
                            if r>135 and r>1.23*g and g>1.18*b:
                                amber.append(x)
                    self.assertGreater(len(amber),20)
                    xs.append(sum(amber)/len(amber))
            self.assertGreater(xs[1]-xs[0],w*.25)
