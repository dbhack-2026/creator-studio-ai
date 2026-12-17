"""Real encoded cross-topic caption placement regressions, not semantic proof."""
import hashlib
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from creator_studio.caption_placement import plan_caption_placement, write_positioned_ass
from creator_studio.quality import caption_filter

TOPICS = (
    ("technology", "A mobile processor", "requires power.", "bottom"),
    ("science", "The ancient river", "eroded the rock.", "top"),
    ("travel", "The railway crosses", "the valley.", "bottom"),
    ("finance", "Interest rates affect", "bond prices.", "both"),
)


def ff(*args,cwd=None):
    subprocess.run(["ffmpeg","-nostdin","-v","error",*map(str,args)],cwd=cwd,check=True,timeout=40)


def fixture(root,location):
    # Synthetic subject masks known independently of the placement heuristic.
    for i in range(24):
        im=Image.new("RGB",(360,640),(28,42,53))
        draw=ImageDraw.Draw(im)
        for y in ([43] if location=="top" else [452] if location=="bottom" else [43,452]):
            x=45+i%12*3
            draw.rectangle((x,y,x+240,y+105),fill=(150,100,65))
            for k in range(9):
                draw.rectangle((x+k*25,y+8,x+k*25+12,y+96),fill=(25,60,90))
        im.save(root/f"frame-{i:03}.png")
    ff("-framerate","6","-i",root/"frame-%03d.png","-f","lavfi","-i",
       "sine=frequency=440:duration=4","-vf","fps=30,format=yuv420p","-c:v","libx264",
       "-threads","2","-c:a","aac","-t","4",root/"segment-01.mp4")


def text_pixels(video,root):
    png=root/"sample.png"
    ff("-y","-ss","1","-i",video,"-frames:v","1",png)
    im=Image.open(png).convert("RGB")
    return [(x,y) for y in range(im.height) for x in range(im.width) if min(im.getpixel((x,y)))>210]


def audio_hash(path):
    pcm=subprocess.check_output(["ffmpeg","-nostdin","-v","error","-i",str(path),
                                 "-map","0:a:0","-f","s16le","-"],timeout=30)
    return hashlib.sha256(pcm).hexdigest()


@unittest.skipUnless(shutil.which("ffmpeg"),"FFmpeg required")
class CaptionPlacementTests(unittest.TestCase):
    def test_actual_cross_topic_exports(self):
        for topic,line1,line2,location in TOPICS:
            with self.subTest(topic=topic), tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                fixture(root,location)
                srt=root/"captions.srt"
                srt.write_text(f"1\n00:00:00,100 --> 00:00:03,900\n{line1}\n{line2}\n")
                initial=srt.read_bytes()
                report=plan_caption_placement(root,["segment-01.mp4"],[4.])
                expected="top" if location=="bottom" else "bottom"
                self.assertEqual(report["shots"][0]["placement"],expected,report)
                self.assertFalse(report["subject_collision_verified"])
                if location=="both":
                    self.assertEqual(report["shots"][0]["reason"],"no_clear_alternative")
                before,after=root/"before.mp4",root/"after.mp4"
                for path,vf in ((before,caption_filter(True)),
                                (after,"ass=captions_positioned.ass" if report["moved_cues"] else caption_filter(True))):
                    ff("-i",root/"segment-01.mp4","-vf",vf,"-c:v","libx264","-threads","2",
                       "-c:a","copy",path,cwd=root)
                    ff("-xerror","-i",path,"-f","null","-")
                a,b=text_pixels(before,root),text_pixels(after,root)
                self.assertGreater(len(a),20);self.assertGreater(len(b),20)
                self.assertGreater(min(y for x,y in a),450)
                if expected=="top":
                    self.assertLess(max(y for x,y in b),130)
                    # Ground truth mask: known moving rectangle is in lower band.
                    self.assertGreater(sum(45<=x<=310 and 452<=y<=557 for x,y in a),0)
                    self.assertEqual(sum(45<=x<=310 and 452<=y<=557 for x,y in b),0)
                else:
                    self.assertGreater(min(y for x,y in b),450)
                self.assertEqual(audio_hash(before),audio_hash(after))
                self.assertEqual(srt.read_bytes(),initial)
                print(topic,report["shots"][0],len(a),len(b),flush=True)

    def test_unsafe_control_and_cross_cut_abstention(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);srt=root/"captions.srt";out=root/"positioned.ass"
            rows=[{"start_ms":0,"end_ms":1000,"placement":"top"},
                  {"start_ms":1000,"end_ms":2000,"placement":"bottom"}]
            srt.write_text("1\n00:00:00,500 --> 00:00:01,500\nAcross cut\n")
            self.assertEqual(write_positioned_ass(srt,out,rows),0)
            self.assertFalse(out.exists())
            srt.write_text("1\n00:00:00,100 --> 00:00:00,900\n{\\pos(1,1)}unsafe\n")
            with self.assertRaises(ValueError):
                write_positioned_ass(srt,out,rows)
            self.assertFalse(out.exists())
            self.assertEqual(plan_caption_placement(root,["../outside.mp4"],[2.])["status"],"invalid_segment")
            self.assertEqual(plan_caption_placement(root,["segment-01.mp4"]*13,[2.]*13)["status"],"outside_budget")

    def test_mixed_ass_preserves_lower_caption_geometry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            srt=root/"captions.srt"
            srt.write_text("1\n00:00:00,100 --> 00:00:01,900\nUpper scene\n\n2\n00:00:02,100 --> 00:00:03,900\nLower scene\n")
            rows=[{"start_ms":0,"end_ms":2000,"placement":"top"},
                  {"start_ms":2000,"end_ms":4000,"placement":"bottom"}]
            self.assertEqual(write_positioned_ass(srt,root/"captions_positioned.ass",rows),1)
            positions=[]
            for i,vf in enumerate((caption_filter(True),"ass=captions_positioned.ass")):
                png=root/f"lower-{i}.png"
                ff("-f","lavfi","-i","color=c=0x172b38:s=360x640:r=30:d=4",
                   "-vf",vf,"-ss","3","-frames:v","1",png,cwd=root)
                im=Image.open(png).convert("RGB")
                pts=[(x,y) for y in range(im.height) for x in range(im.width) if min(im.getpixel((x,y)))>210]
                positions.append((min(x for x,y in pts),max(x for x,y in pts),
                                  min(y for x,y in pts),max(y for x,y in pts)))
            self.assertEqual(positions[0],positions[1])
