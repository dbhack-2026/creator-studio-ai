"""Measured chunk timing changes actual exported graphic beats, not just metadata."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageChops, ImageStat

from creator_studio.clips import assemble_preview, render_clip
from creator_studio.engine import font, run
from creator_studio.motion_design import draw_graphic, draw_overlays, label_schedule


def speech_fixture(text, path, *args, **kwargs):
    # Identical audio for both runs: first phrase lasts 3 seconds, second 1.
    # Two tones make chunk boundaries deterministic without paid TTS.
    run(["ffmpeg","-v","error","-y","-f","lavfi","-i","sine=frequency=500:duration=3",
         "-f","lavfi","-i","sine=frequency=900:duration=1",
         "-filter_complex","[0:a][1:a]concat=n=2:v=0:a=1","-ar","24000",str(path)])
    left,right=text.split(", ",1)
    return [(left+",",3.),(right,1.)]


def frame(video, at):
    raw=subprocess.run(["ffmpeg","-v","error","-ss",str(at),"-i",str(video),
                        "-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","-"],
                       check=True,capture_output=True,timeout=20).stdout
    return Image.frombytes("RGB",(640,360),raw)


def mad(a,b,region):
    return sum(ImageStat.Stat(ImageChops.difference(a.crop(region),b.crop(region))).mean)/3


def project(title, phrases):
    scenes=[]
    for i,(left,right) in enumerate(phrases):
        scenes.append({"scene_id":f"scene-{i}","subject":title,"action":"changes","setting":"context",
                       "narration":f"{left}, {right}.","media_strategy":"adaptive",
                       "visual_goal":"explain_process",
                       "graphic":{"layout":"sequence","labels":[left,right],
                                  **({"motion":"stage_progression"} if i else {})}})
    return {"schema_version":1,"title":title,"format":"landscape","scenes":scenes}


class MeasuredVisualBeatTests(unittest.TestCase):
    def test_valid_and_invalid_chunks(self):
        text="First heat water, then steam rises."
        labels=["First heat water","then steam rises"]
        valid=[("First heat water,",3.),("then steam rises.",1.)]
        s=label_schedule(text,labels,4.,valid,first_at_zero=True)
        self.assertEqual(s["starts_seconds"],[0.,3.])
        self.assertEqual(s["measured_chunk_count"],2)
        self.assertFalse(s["word_alignment_verified"])
        for invalid in ([],[("First heat water,",3.),("then ice falls.",1.)],
                        [(text,4.)],[("First heat water,",True),("then steam rises.",3.)],
                        [("First heat water,",float("nan")),("then steam rises.",1.)],
                        [("First heat water,",1.),("then steam rises.",1.)],
                        [("First heat water,",3.99),("then steam rises.",.01)]):
            s=label_schedule(text,labels,4.,invalid)
            self.assertEqual(s["method"],"estimated_narration_word_offsets")
            self.assertEqual(s["starts_seconds"],[0.,2.])

    def test_overlay_and_static_reveal_share_schedule(self):
        text="First heat water, then steam rises."
        graphic={"layout":"sequence","labels":["First heat water","then steam rises"]}
        chunks=[("First heat water,",3.),("then steam rises.",1.)]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ev={}
            annotations=draw_overlays(root,graphic,text,"Energy",(640,360),font,4.,1,
                                      chunks=chunks,timing_evidence=ev)
            self.assertEqual([a[3] for a in annotations],[0.,3.])
            self.assertEqual(ev["measured_chunk_count"],2)
            ev={}
            _,regions=draw_graphic(root/"plate.png",graphic,text,"Energy","Water",(640,360),font,
                                   seconds=4.,chunks=chunks,timing_evidence=ev)
            self.assertEqual([r[-1] for r in regions],[0.,.75])
            self.assertEqual(ev["starts_seconds"],[0.,3.])

    def test_two_complete_actual_before_after_previews(self):
        cases=[("energy",[("First heat water","then steam rises"),("First collect steam","then drive turbines")]),
               ("garden",[("First plant seeds","then roots grow"),("First water soil","then leaves emerge")])]
        env={"CREATOR_CLOUD":"0","CREATOR_SEMANTIC_MODEL":"","CREATOR_SCHEMATIC_3D":"0",
             "CREATOR_LOCAL_MUSIC":""}
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,env):
            for title,phrases in cases:
                with self.subTest(title=title):
                    spec=project(title,phrases)
                    work=Path(tmp)/title
                    selections=[]
                    for measured in (False,True):
                        def synth(text,path,*args,**kwargs):
                            chunks=speech_fixture(text,path)
                            return chunks if measured else []
                        versions={}
                        with patch("creator_studio.engine.speak",synth):
                            for scene in spec["scenes"]:
                                rec=render_clip(spec,work,scene["scene_id"])
                                versions[scene["scene_id"]]=rec["version"]
                                evidence=rec["visual_source"]["graphic_beat_schedule"]
                                self.assertEqual(evidence["starts_seconds"],[0.,3. if measured else 2.])
                                self.assertEqual(evidence["measured_chunk_count"],2 if measured else 0)
                        result=assemble_preview(spec,work,versions)
                        self.assertFalse(result["editorially_verified"])
                        self.assertEqual(result["caption_audit"]["status"],"measured")
                        path=work/"previews"/result["export_id"]/result["video"]
                        run(["ffmpeg","-v","error","-xerror","-i",str(path),"-f","null","-"])
                        selections.append((versions,path,result))
                    before,after=selections
                    self.assertAlmostEqual(before[2]["quality"]["duration"],after[2]["quality"]["duration"],delta=.05)
                    for i,scene in enumerate(spec["scenes"]):
                        files=[work/"clips"/scene["scene_id"]/v[0][scene["scene_id"]]/"final.mp4" for v in selections]
                        # At 2.65 seconds the legacy second phase is visible;
                        # measured timing still holds the first phrase. Compare
                        # the center/right visual region outside caption area.
                        region=(350,100,600,235) if i==0 else (70,95,570,230)
                        difference=mad(frame(files[0],2.65),frame(files[1],2.65),region)
                        settled=mad(frame(files[0],3.75),frame(files[1],3.75),region)
                        print(title,scene["scene_id"],"mid-beat MAD",round(difference,2),
                              "settled MAD",round(settled,2),flush=True)
                        self.assertGreater(difference,2.)
                        self.assertLess(settled,difference)
