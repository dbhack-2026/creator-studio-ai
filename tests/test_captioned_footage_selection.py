"""Exercise actual subtitle burns and bounded segment selection with pixel controls."""
import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from creator_studio import hybrid_footage as hf, web_handoff
from creator_studio.engine import timed_captions
from test_mixed_studio import TOPICS, source_clip


class CaptionSensitiveVerifier:
    """Pixel-based control, not a trained semantic model."""
    def __init__(self, allow_marked=True):
        self.allow_marked = allow_marked

    def score(self, image, text):
        rgb = image.convert("RGB")
        w, h = rgb.size
        # All clean frames pass. In the captioned frames, only the later
        # window has the blue fixture mark. This exercises actual pixels
        # reaching the model and the fallback path without network models.
        lower = rgb.crop((0, int(.70*h), w, int(.88*h)))
        glyphs = sum(min(p)>215 for p in lower.getdata())
        marker = rgb.getpixel((w//2, h//8))
        marked = marker[2]>180 and marker[0]<90
        return .7 if glyphs<8 or (marked and self.allow_marked) else .05


def run(*args):
    subprocess.run(["ffmpeg","-v","error","-y",*map(str,args)],check=True,timeout=45)


class CaptionedFootageTests(unittest.TestCase):
    def test_burned_captions_trigger_second_window_or_fallback(self):
        for idx,(topic,_,__) in enumerate(TOPICS+ (("currency exchange","coin","wallet"),)):
            with self.subTest(topic=topic), tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                clip,_=source_clip(root,topic,idx)
                source=root/"approved.mp4"
                run("-i",clip,"-i",clip,"-filter_complex",
                    "[0:v]scale=540:960,fps=30[a];[1:v]scale=540:960,fps=30,drawbox=x=210:y=90:w=120:h=60:color=blue:t=fill[b];[a][b]concat=n=2:v=1:a=0",
                    "-c:v","libx264","-threads","2",source)
                fallback=root/"fallback.mp4"
                run("-f","lavfi","-i","color=c=0x18222e:s=360x640:r=30:d=4","-c:v","libx264",fallback)
                scene={"query":topic,"narration":f"The subject is {topic}."}
                manifest=root/"handoff.json"
                item={"status":"operator_reviewed","source":f"https://www.pexels.com/video/fixture-{idx+100}/",
                      "license":"Pexels License","license_url":"https://www.pexels.com/license/",
                      "acquisition":"official_download","restrictions_cleared":True,"creator":"Synthetic fixture",
                      "shot_key":web_handoff.shot_key(topic,scene["narration"]),
                      "sha256":hashlib.sha256(source.read_bytes()).hexdigest(),"file":source.name,"title":topic}
                manifest.write_text(json.dumps({"version":1,"items":[item]}))
                entries=web_handoff.load_handoff(manifest)
                lines=timed_captions(scene["narration"],[],0,4,1)[0]
                args=(entries,scene,CaptionSensitiveVerifier(),set(),fallback,root/"chosen.mp4",4,(360,640))
                m,_,old=hf.choose_footage(*args)
                self.assertIsNotNone(m)
                self.assertEqual(old["source_start_seconds"],0)
                m,_,new=hf.choose_footage(*args,caption_lines=lines)
                self.assertIsNotNone(m)
                self.assertGreater(new["source_start_seconds"],3)
                first,last=new["attempts"][0]["segments"]
                self.assertEqual(first["stage"],"caption_semantics")
                self.assertTrue(last["captioned_semantic_evidence"]["accepted"])
                bad_args=(*args[:2],CaptionSensitiveVerifier(False),*args[3:])
                m,_,bad=hf.choose_footage(*bad_args,caption_lines=lines)
                self.assertIsNone(m)
                self.assertFalse(args[5].exists())
                self.assertEqual(len(bad["attempts"][0]["segments"]),2)
                self.assertFalse(list(root.glob("footage-caption-check-*")))
                print(topic,old["source_start_seconds"],new["source_start_seconds"],bad["chosen"],flush=True)
