from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import shutil
import subprocess

from PIL import Image, ImageChops, ImageStat
from creator_studio.engine import font, render, validate
from creator_studio.motion_design import draw_graphic, reveal_filter, validate_graphic

FIXTURES = [
    ("Battery storage", "Charge and discharge are different operating modes.", "comparison", ["Charge", "discharge"]),
    ("Volcanic processes", "Magma rises, gases expand, and lava flows.", "sequence", ["Magma rises", "gases expand", "lava flows"]),
    ("Rail travel", "Find the station, choose the platform, and board the train.", "sequence", ["station", "platform", "board the train"]),
]


class MotionDesignTests(unittest.TestCase):
    def test_cross_topic_validation_and_native_design(self):
        for title, narration, layout, labels in FIXTURES:
            with self.subTest(title=title), tempfile.TemporaryDirectory() as tmp:
                scene = {"heading":title, "narration":narration, "graphic":{"layout":layout,"labels":labels}}
                self.assertEqual(validate({"title":title,"scenes":[scene]})["scenes"][0]["graphic"],scene["graphic"])
                for size in ((1920,1080),(1080,1920)):
                    dest = Path(tmp)/"graphic.png"
                    color, regions = draw_graphic(dest,scene["graphic"],narration,title,title,size,font)
                    with Image.open(dest) as image:
                        self.assertEqual(image.size,size)
                    self.assertEqual(len(regions),len(labels))
                    self.assertTrue(all(y+h <= size[1]*.67 for x,y,w,h,t in regions))
                    self.assertEqual(sorted(t for x,y,w,h,t in regions),[t for x,y,w,h,t in regions])
                    self.assertIn("drawbox",reveal_filter(color,regions,4))

    def test_reject_unrelated_duplicate_reversed_and_unbounded_labels(self):
        for labels in (["bus","snow covered car"],["charge","charge"],["discharge","charge"],["charge","discharge","modes"],["charge","x"*100]):
            with self.subTest(labels=labels), self.assertRaises(ValueError):
                validate_graphic({"layout":"comparison","labels":labels},FIXTURES[0][1])

    def test_negative_fixtures_across_topics(self):
        for title, narration, layout, labels in FIXTURES:
            with self.subTest(title=title), self.assertRaises(ValueError):
                validate_graphic({"layout":layout,"labels":[labels[0],"snow covered car"]},narration)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_actual_render_and_provenance(self):
        title,narration,layout,labels = FIXTURES[1]
        spec = {"title":title,"format":"landscape","stock":True,"scenes":[{
            "heading":title,"narration":narration,"query":"volcano","graphic":{"layout":layout,"labels":labels},
            "source_url":"https://example.org/source"}]}
        # Deterministic test audio, not a neural voice claim. Exercise normal mux/caption pipeline.
        def fixture_voice(text, path, *args, **kwargs):
            subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","sine=frequency=220:duration=3","-ar","24000",str(path)], check=True)
            return []
        with tempfile.TemporaryDirectory() as tmp, patch("creator_studio.engine.speak",fixture_voice), patch("creator_studio.engine.search_stock",side_effect=AssertionError("Unexpected network")):
            directory = Path(tmp)
            result = render(spec,directory,resolution=360)
            shot = result["visual_sources"][0]
            self.assertEqual(shot["kind"],"original_motion_graphic")
            self.assertEqual(shot["graphic_labels"],labels)
            self.assertEqual(shot["graphic_source_url"],"https://example.org/source")
            self.assertEqual(shot["graphic_claim_verification"],"unverified")
            self.assertNotIn("placeholder_illustrations",result["quality_review"]["blockers"])
            self.assertEqual(result["quality"]["video_codec"],"h264")
            for time, name in (("0.1","early"),("2.8","late")):
                subprocess.run(["ffmpeg","-v","error","-y","-ss",time,"-i",str(directory/"segment-01.mp4"),"-frames:v","1",str(directory/(name+".png"))],check=True)
            with Image.open(directory/"early.png") as early, Image.open(directory/"late.png") as late:
                delta = ImageChops.difference(early.crop((430,198,560,218)),late.crop((430,198,560,218)))
                self.assertGreater(sum(ImageStat.Stat(delta).mean)/3, 10)
