"""Real encoded comparisons for data-driven schematic animation primitives."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageChops, ImageStat

from creator_studio.engine import render, run, validate
from creator_studio.planner import plan_script
from creator_studio.frame_motion import sample_shot
from creator_studio.visual_plan import Capability

CASES = [
    ("Turbine", "rotor", "turns", "generator", "A rotor turns around its axis and produces movement.", ["rotor turns","produces movement"], "rotation"),
    ("Water freezing", "water", "freezes", "cold", "First water cools, then ice crystals form.", ["water cools","ice crystals form"], "stage_progression"),
    ("Railway coupling", "carriages", "separate", "railway", "The coupling unlocks and the carriages separate.", ["coupling unlocks","carriages separate"], "separation"),
]


def project(case, motion=True):
    title, subject, action, setting, narration, labels, kind = case
    graphic={"layout":"sequence","labels":labels}
    if motion:
        graphic["motion"]=kind
    return {"schema_version":1,"title":title,"format":"landscape","stock":False,
            "scenes":[{"scene_id":"shot-01","subject":subject,"action":action,"setting":setting,
                "narration":narration,"media_strategy":"adaptive","visual_goal":"explain_process" if kind=="stage_progression" else "show_action",
                "graphic":graphic}]}


class SchematicMotionTests(unittest.TestCase):
    def test_strict_contract_and_offline_planning(self):
        for case in CASES:
            plan=project(case)
            self.assertEqual(validate(validate(plan)),validate(plan))
        for bad in ("arbitrary code",{"kind":"rotation"},None):
            plan=project(CASES[0])
            plan["scenes"][0]["graphic"]["motion"]=bad
            with self.assertRaises(ValueError):
                validate(plan)
        plan=project(CASES[0])
        plan["scenes"][0]["graphic"].update(layout="comparison")
        with self.assertRaises(ValueError):
            validate(plan)
        p=plan_script("Water cycle","First water evaporates, then clouds form.")
        self.assertEqual(p["scenes"][0]["graphic"]["motion"],"stage_progression")
        p=plan_script("A turning point","The announcement turns the discussion around.")
        self.assertNotIn("motion",p["scenes"][0]["graphic"])

    def test_adaptive_fallback_does_not_replace_requested_motion_with_still(self):
        plan=project(CASES[0])
        plan["stock"]=True
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
                "CREATOR_CLOUD":"0","CREATOR_SEMANTIC_MODEL":"fixture"}), \
                patch("creator_studio.engine.SemanticVerifier"):
            with patch("creator_studio.engine.capabilities") as caps:
                from unittest.mock import Mock
                still=Mock(return_value=[])
                caps.return_value=[Capability("local","image",still)]
                report=render(plan,Path(tmp)/"fallback",360)
                self.assertEqual(report["visual_sources"][0]["schematic_motion"],"rotation")
                self.assertEqual(report["visual_sources"][0]["strategy_reason"],"no_admitted_moving_media")
                still.assert_not_called()

    def test_actual_exports_and_continuous_primitive_motion(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for i,case in enumerate(CASES):
                with self.subTest(motion=case[-1]):
                    outs=[]
                    for enabled in (False,True):
                        folder=root/f"{i}-{int(enabled)}"
                        report=render(project(case,enabled),folder,360)
                        shot=report["visual_sources"][0]
                        video=folder/"final.mp4"
                        run(["ffmpeg","-v","error","-i",str(video),"-f","null","-"])
                        self.assertTrue(shot["media_request_fulfilled"])
                        self.assertEqual(shot["kind"],"original_motion_graphic")
                        self.assertFalse(report["credits"])
                        if enabled:
                            self.assertEqual(shot["schematic_motion"],case[-1])
                            self.assertTrue(shot["schematic_is_abstract"])
                            self.assertFalse(shot["subject_motion_verified"])
                        else:
                            self.assertNotIn("schematic_motion",shot)
                        frames=[]
                        for n,fraction in enumerate((.28,.48,.68,.88)):
                            png=folder/f"sample-{n}.png"
                            run(["ffmpeg","-v","error","-ss",str(shot["duration_seconds"]*fraction),
                                 "-i",str(video),"-frames:v","1",str(png)])
                            with Image.open(png) as frame:
                                self.assertEqual(frame.size,(640,360))
                                frames.append(frame.convert("RGB").crop((110,75,530,210)))
                        changes=[sum(ImageStat.Stat(ImageChops.difference(a,b)).mean)/3 for a,b in zip(frames,frames[1:])]
                        evidence=sample_shot(video,0,shot["duration_seconds"])
                        outs.append((shot["duration_seconds"],changes,evidence.get("candidate_seconds",0)))
                    old,new=outs
                    self.assertAlmostEqual(old[0],new[0],delta=.001)
                    # At least two separated in-shot body changes; avoid measuring
                    # caption changes or claiming that any motion proves relevance.
                    self.assertGreaterEqual(sum(d>1.5 for d in new[1]),2)
                    print(case[0], "duration",round(new[0],3),"body RGB delta",
                          [round(x,2) for x in old[1]],"->",[round(x,2) for x in new[1]],
                          "localized motion proxy",old[2],"->",new[2],flush=True)


if __name__=="__main__":
    unittest.main()
