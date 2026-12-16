from unittest import TestCase
from creator_studio.planner import plan_story

class CreativeDirectionTests(TestCase):
    def test_direction_contract(self):
        for topic in ("smart glasses", "volcanic eruption", "mountain railway"):
            with self.subTest(topic=topic):
                result = plan_story(topic, ["A reviewed example."], ["https://example.org/source"])
                direction = result["direction"]
                shots = direction["shots"]
                self.assertEqual(len(shots), len(result["project"]["scenes"]))
                self.assertEqual(direction["execution_status"], "draft_not_rendered")
                self.assertEqual(shots[1]["source_url"], "https://example.org/source")
                self.assertEqual(len({s["purpose"] for s in shots}), 4)
                self.assertGreater(len({s["camera"] for s in shots}), 2)
                for i, shot in enumerate(shots):
                    self.assertGreater(shot["duration_seconds"], 0)
                    self.assertIn(topic, shot["query"])
                    if i:
                        self.assertAlmostEqual(shot["start_seconds"],
                            shots[i-1]["start_seconds"] + shots[i-1]["duration_seconds"])
                self.assertAlmostEqual(direction["duration_seconds"],
                    shots[-1]["start_seconds"] + shots[-1]["duration_seconds"])
