import copy
import io
import math
import os
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from creator_studio import (ltx25_assembly as a, ltx25_production as p,
                            ltx25_intake as intake, narration_asset)
from test_ltx25_intake import frame, encode
from test_ltx25_production import story, scene


def wav(seconds, frequency=220):
    """Synthetic test signal, not speech or music; clock/level fixture only."""
    rate=24000
    data=io.BytesIO()
    with wave.open(data,"wb") as out:
        out.setparams((1,2,rate,0,"NONE","not compressed"))
        out.writeframes(b"".join(struct.pack("<h",int(4600*math.sin(2*math.pi*frequency*i/rate)))
                                 for i in range(int(seconds*rate))))
    return data.getvalue()


class NativeAssemblyTests(unittest.TestCase):
    def test_full_story_narration_preflight_and_overlong_hold(self):
        with tempfile.TemporaryDirectory() as t, patch.dict(os.environ,{
                "CREATOR_CLOUD":"0","CREATOR_NARRATION_ROOT":t}):
            s=story()
            scenes=[b["scene"] for c in s["chapters"] for b in c["beats"]]
            voices={x["scene_id"]:narration_asset.stage(wav(1.25),x["narration"]) for x in scenes}
            report=a.preflight(s,voices)
            self.assertEqual(report["shot_count"],15)
            self.assertEqual(report["duration_seconds"],30)
            self.assertEqual(report["rows"][-1]["end_sample_exclusive"],1440000)
            self.assertEqual(report["rows"][1]["start_frame"],48)
            self.assertEqual(report["rows"][0]["speech_end_sample_exclusive"],62400)
            self.assertFalse(report["time_stretched"])
            self.assertFalse(report["rows"][0]["spoken_text_verified"])
            self.assertFalse(report["rows"][0]["word_alignment_verified"])
            incomplete=dict(voices);incomplete.pop("s0")
            with self.assertRaisesRegex(ValueError,"Exactly one"):
                a.preflight(s,incomplete)
            voices["s0"]=narration_asset.stage(wav(2.01),scenes[0]["narration"])
            with self.assertRaisesRegex(ValueError,"exceeds two-second"):
                a.preflight(s,voices)
            voices["s0"]=narration_asset.stage(wav(1),scenes[0]["narration"])
            (Path(t)/voices["s0"]["file"]).write_bytes(wav(1.1))
            with self.assertRaisesRegex(ValueError,"SHA-256"):
                a.preflight(s,voices)

    def test_stage_recordings_requires_exact_text_mapping_and_duration(self):
        with tempfile.TemporaryDirectory() as t, patch.dict(os.environ,{
                "CREATOR_CLOUD":"0","CREATOR_NARRATION_ROOT":str(Path(t)/"assets")}):
            root=Path(t);s=story()
            clip=root/"voice.wav";clip.write_bytes(wav(1.25))
            paths={b["scene"]["scene_id"]:clip for c in s["chapters"] for b in c["beats"]}
            s["chapters"][0]["beats"][1]["scene"]["narration"]="A different line."
            with self.assertRaisesRegex(ValueError,"different lines"):
                a.stage_recordings(s,paths)
            self.assertFalse((root/"assets").exists())
            s["chapters"][0]["beats"][1]["scene"]["narration"]="The cart moves onward."
            clip.write_bytes(wav(2.1))
            with self.assertRaisesRegex(ValueError,"exceeds two-second"):
                a.stage_recordings(s,paths)
            self.assertFalse((root/"assets").exists())
            clip.write_bytes(wav(1.25))
            assets,report=a.stage_recordings(s,paths)
            self.assertEqual(len(assets),15)
            self.assertEqual(len(list((root/"assets").glob("*.wav"))),1)
            self.assertTrue(report["narration_duration_measured"])
            with self.assertRaisesRegex(ValueError,"reviewed prefix"):
                a.assemble_story(s,[],assets,root/"incomplete.mp4")
            self.assertFalse((root/"incomplete.mp4").exists())

    def test_real_two_shot_assembly_preserves_clock_and_review_gate(self):
        with tempfile.TemporaryDirectory() as t, patch.dict(os.environ,{
                "CREATOR_CLOUD":"0","CREATOR_VIDEO_ROOT":str(Path(t)/"assets"),
                "CREATOR_NARRATION_ROOT":str(Path(t)/"voices")}):
            root=Path(t)
            d={"version":1,"title":"Cart test","format":"landscape","style":"fixed daylight",
               "scenes":[scene("first"),scene("second")]}
            still=root/"first.png";frame(0).save(still)
            prefix=[]
            for i,s in enumerate(d["scenes"]):
                bundle=root/f"bundle-{i}"
                p.resume(d,prefix,bundle,keyframe=still if i==0 else None)
                source=root/f"src-{i}.mp4";encode(source,48*i)
                receipt=root/f"receipt-{i}.json"
                intake.import_result(d,bundle,source,receipt)
                review=p.attest(d,bundle,receipt,visual_pass=True,action_pass=True,evidence="Synthetic test fixture")
                prefix.append((bundle,receipt,review))
            voices={s["scene_id"]:narration_asset.stage(wav(1.5,220+i*30),s["narration"])
                    for i,s in enumerate(d["scenes"])}
            out=root/"draft.mp4"
            with self.assertRaisesRegex(ValueError,"incomplete"):
                a.assemble_chapter(d,prefix[:1],voices,out)
            self.assertFalse(out.exists())
            bad=copy.deepcopy(prefix);bad[-1][2]["action_pass"]=False
            with self.assertRaisesRegex(ValueError,"action review"):
                a.assemble_chapter(d,bad,voices,out)
            self.assertFalse(out.exists())
            report=a.assemble_chapter(d,prefix,voices,out)
            self.assertEqual(report["clock"],{"frames":96,"duration_seconds":4.0,"width":1280,"height":720})
            self.assertEqual(report["rows"][1]["start_sample"],96000)
            self.assertTrue(report["audio"]["passes"])
            self.assertFalse(report["anchor_frames_displayed"])
            self.assertFalse(report["source_audio_reused"])
            self.assertFalse(report["published"])
            self.assertTrue(out.stat().st_size>0)
            with self.assertRaisesRegex(ValueError,"new MP4"):
                a.assemble_chapter(d,prefix,voices,out)


if __name__=="__main__":
    unittest.main()
