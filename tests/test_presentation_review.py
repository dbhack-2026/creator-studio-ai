"""Regression for the rejected 36-second presentation-like output."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import shutil
import subprocess
from PIL import Image, ImageChops, ImageStat
from creator_studio.editorial import assess_presentation
from creator_studio.engine import render
from creator_studio.motion_design import draw_overlays
from creator_studio.engine import font

class PresentationReviewTests(unittest.TestCase):
    def test_rejected_slide_dominance_across_topics(self):
        for topic in ("battery technology","volcano science","rail travel"):
            with self.subTest(topic=topic):
                shots=[{"kind":"original_motion_graphic","duration_seconds":s} for s in (13,11,12.134)]
                review=assess_presentation(shots,narration_engine="flite")
                self.assertEqual(review["slide_screen_fraction"],1)
                self.assertIn("standalone_slide_dominance",review["blockers"])
                self.assertIn("non_neural_preview_voice",review["blockers"])
                self.assertIn("long_uninterrupted_shot",review["blockers"])

    def test_duration_not_count_and_no_false_readiness(self):
        clips=[{"kind":"stock_footage","duration_seconds":2,"semantic_evidence":{"accepted":True}}]*5
        slides=[{"kind":"original_motion_graphic","duration_seconds":20}]
        self.assertIn("standalone_slide_dominance",assess_presentation(clips+slides,narration_engine="kokoro")["blockers"])
        candidate=assess_presentation(clips+[{"kind":"original_motion_graphic","duration_seconds":1}],narration_engine="kokoro", frame_motion={"status":"sampled","candidate_screen_fraction":.8})
        self.assertEqual(candidate["status"],"candidate_pending_human_review")
        self.assertTrue(candidate["requires_human_review"])
        self.assertEqual(assess_presentation([{"kind":"stock_footage"}],narration_engine="kokoro")["status"],"insufficient_evidence")
        self.assertIn("insufficient_verified_footage_or_animated_3d",assess_presentation([{"kind":"stock_footage","duration_seconds":6}],narration_engine="kokoro")["blockers"])

    def test_annotations_are_small_and_timed(self):
        with tempfile.TemporaryDirectory() as tmp:
            for size in ((1920,1080),(1080,1920)):
                overlays=draw_overlays(Path(tmp),{"layout":"sequence","labels":["magma rises","lava flows"],"placement":"overlay"},"magma rises and lava flows","Volcano",size,font,6,1)
                self.assertEqual(len(overlays),2)
                for path,x,y,start,end in overlays:
                    with Image.open(path) as im:
                        self.assertEqual(im.mode,"RGBA")
                        self.assertLess(im.width*im.height/(size[0]*size[1]),.09)
                    self.assertLessEqual(end-start,2.5)
                self.assertLessEqual(overlays[0][-1],overlays[1][-2])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_overlay_preserves_moving_background_and_missing_media_does_not_make_slide(self):
        def voice(text,path,*args,**kwargs):
            subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","sine=frequency=220:duration=3","-ar","24000",str(path)],check=True)
            return []
        spec={"title":"Motion fixture","format":"landscape","stock":True,"scenes":[{"narration":"Magma rises and lava flows.","query":"volcano","graphic":{"layout":"sequence","labels":["magma rises","lava flows"],"placement":"overlay"}}]}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            source=root/"source.mp4"
            subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","testsrc2=size=640x360:rate=30:duration=4","-threads","1","-c:v","libx264",str(source)],check=True)
            match={"url":"https://videos.pexels.com/fixture.mp4","source":"https://example.org/test","duration":4,"kind":"video","provider":"pexels","license":"fixture","title":"volcano"}
            with patch("creator_studio.engine.speak",voice),patch("creator_studio.engine.search_stock",return_value=[match]),patch("creator_studio.engine.download_stock",side_effect=lambda url,dest:shutil.copyfile(source,dest)):
                result=render(spec,root/"with",360)
            self.assertEqual(result["visual_sources"][0]["kind"],"stock_footage")
            self.assertEqual(result["visual_sources"][0]["annotation_status"],"rendered")
            self.assertEqual(result["presentation_review"]["slide_screen_fraction"],0)
            self.assertEqual(result["frame_motion_review"]["status"],"sampled")
            self.assertFalse(result["frame_motion_review"]["purposeful_motion_verified"])
            self.assertEqual(result["presentation_review"]["frame_motion_candidate_fraction"],result["frame_motion_review"]["candidate_screen_fraction"])
            self.assertTrue(result["visual_sources"][0]["duration_seconds"]>0)
            for media,name in ((source,"source"),(root/"with"/"segment-01.mp4","overlay")):
                subprocess.run(["ffmpeg","-v","error","-y","-ss","0.4","-i",str(media),"-frames:v","1",str(root/(name+".png"))],check=True)
            with Image.open(root/"source.png") as original, Image.open(root/"overlay.png") as rendered:
                delta=ImageChops.difference(original,rendered)
                annotated=sum(ImageStat.Stat(delta.crop((55,40,440,74))).mean)/3
                outside=sum(ImageStat.Stat(delta.crop((55,180,440,320))).mean)/3
                self.assertGreater(annotated,20)
                self.assertLess(outside,8)
            with patch("creator_studio.engine.speak",voice),patch("creator_studio.engine.search_stock",return_value=[]),patch("creator_studio.engine.pexels.discover",return_value=[]):
                fallback=render(spec,root/"without",360)
            self.assertEqual(fallback["visual_sources"][0]["kind"],"editorial_illustration")
            self.assertEqual(fallback["visual_sources"][0]["annotation_status"],"omitted_no_media_or_duration")
            self.assertIn("standalone_slide_dominance",fallback["presentation_review"]["blockers"])
