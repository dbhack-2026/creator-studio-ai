"""Explicit production direction; no automatic topic/asset substitution."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from creator_studio.mechanism_3d import recipe, prepare_mechanism, FRAMES, FPS
from creator_studio.hybrid_demo import build_spec
from creator_studio.engine import validate


class MechanismDirectionTests(unittest.TestCase):
    def test_explicit_recipes_and_negative_topics(self):
        for mechanism, subject, target in (("power","battery","chip"),
                                            ("power","battery","bulb"),
                                            ("rail","train","station"), ("recording","camera","shield")):
            with self.subTest(subject=subject,target=target):
                key, query=recipe(dict(mechanism=mechanism,subject=subject,target=target))
                self.assertEqual(key,(mechanism,subject,target))
                self.assertEqual(set(query.split()),set(key))
        for mechanism, subject, target in (("power","battery","train"),
                                            ("eruption","volcano","lava"),
                                            ("trade","market","bond"),
                                            ("rail","car","station"),
                                            ("recording","phone","shield"),
                                            ("power","../../battery","chip"),
                                            ("power",["battery"],"chip")):
            with self.subTest(subject=subject):
                with self.assertRaises(ValueError):
                    recipe(dict(mechanism=mechanism,subject=subject,target=target))
        self.assertEqual(FRAMES/FPS,4)

    def test_opt_in_routing_and_budget(self):
        base=build_spec()
        revised=build_spec(mechanism_studio=True,cleared_footage=True)
        self.assertEqual([s["narration"] for s in base["scenes"]],
                         [s["narration"] for s in revised["scenes"]])
        self.assertEqual([i for i,s in enumerate(revised["scenes"]) if s.get("studio_alternative")],[3])
        self.assertEqual([i for i,s in enumerate(revised["scenes"]) if s.get("footage_alternative")],[1,6])
        self.assertEqual(validate(revised)["scenes"][3]["query"],"battery power chip")
        with self.assertRaises(ValueError):
            build_spec(mechanism_studio=True,mixed_studio=True)

    def test_cloud_blocks_before_io(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"CREATOR_CLOUD":"1"}):
            with self.assertRaises(ValueError):
                with prepare_mechanism(Path(tmp),dict(mechanism="power",subject="battery",target="chip")):
                    self.fail("cloud rendering must not occur")
            self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_incomplete_frames_rejected(self):
        from creator_studio.mechanism_3d import package_mechanism
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"frame-0001.png").touch()
            with self.assertRaises(ValueError):
                package_mechanism(root,dict(mechanism="power",subject="battery",target="chip"))
            self.assertFalse((root/"manifest.json").exists())

    def test_circuit_contacts_and_conventional_direction(self):
        from creator_studio.mechanism_3d import circuit_choreography
        plan=circuit_choreography()
        self.assertAlmostEqual(plan["dock_y"]+plan["terminal_offset_y"],plan["contact_y"])
        self.assertLess(plan["start_y"]+plan["terminal_offset_y"],plan["contact_y"])
        self.assertGreater(plan["dock_frame"],1)
        self.assertLess(plan["dock_frame"],plan["end_frame"])
        self.assertEqual(plan["end_frame"],FRAMES)
        positive,negative=plan["traces"]
        self.assertEqual((positive["polarity"],negative["polarity"]),("+","-"))
        self.assertGreater(positive["end_y"],positive["start_y"])
        self.assertLess(negative["end_y"],negative["start_y"])
        self.assertEqual(positive["start_y"],negative["end_y"])
        self.assertEqual(positive["end_y"],negative["start_y"])
        self.assertEqual((positive["direction"],negative["direction"]),(1,-1))


    def test_privacy_shutter_matches_authored_subject_and_covers_lens(self):
        from creator_studio.mechanism_3d import shutter_choreography
        p=shutter_choreography()
        self.assertGreater(p["open_x"]-p["shutter_half_width"],p["lens_x"]+p["lens_radius"])
        self.assertLessEqual(p["closed_x"]-p["shutter_half_width"],p["lens_x"]-p["lens_radius"])
        self.assertGreaterEqual(p["closed_x"]+p["shutter_half_width"],p["lens_x"]+p["lens_radius"])
        self.assertLess(p["start_frame"],p["closed_frame"])
        self.assertLess(p["closed_frame"],p["end_frame"])
        old=build_spec()
        new=build_spec(privacy_studio=True,cleared_footage=True)
        self.assertEqual([s["narration"] for s in old["scenes"]],
                         [s["narration"] for s in new["scenes"]])
        self.assertEqual([i for i,s in enumerate(new["scenes"]) if s.get("studio_alternative")],[5])
        self.assertEqual(validate(new)["scenes"][5]["query"],"recording camera shield")
        for kwargs in ({"mechanism_studio":True},{"mixed_studio":True}):
            with self.assertRaises(ValueError):
                build_spec(privacy_studio=True,**kwargs)
