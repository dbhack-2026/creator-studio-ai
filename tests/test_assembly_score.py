"""Actual multi-clip audio finishing without modifying reviewable clip media."""
import array
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from creator_studio.audio_mix import video_stream_sha256
from creator_studio.clips import assemble_approved, assemble_preview, approve_clip
from creator_studio.engine import run
from creator_studio.planner import plan_script
from creator_studio.production import produce_script

CASES=[
    ("Geology", "Magma rises through cracks in the crust. Hot lava spreads across the surface. The rock cools over time."),
    ("Bread making", "Mix flour with water in a bowl. Let the dough rest before baking. The crust gains a golden colour."),
    ("Clean energy", "Panels collect light from the sun. Batteries store energy for later use. Electricity flows through the system."),
]


def voice_fixture(text,path,*args,**kwargs):
    # High test tone allows the low-frequency procedural score to be
    # independently measured from the final decoded AAC near each cut.
    run(["ffmpeg","-v","error","-y","-f","lavfi","-i",
         "sine=frequency=900:duration=3.2","-ar","24000",str(path)])


def low_band_rms(path,center):
    raw=subprocess.run(["ffmpeg","-v","error","-ss",f"{center-.20:.6f}","-i",str(path),
                        "-t","0.4","-vn","-af","lowpass=f=330,lowpass=f=330,lowpass=f=330",
                        "-ar","8000","-ac","1","-f","s16le","-"],
                       check=True,capture_output=True,timeout=30).stdout
    samples=array.array("h");samples.frombytes(raw)
    if not samples:
        raise RuntimeError("Audio sample unavailable")
    return math.sqrt(sum(v*v for v in samples)/len(samples))


class AssemblyScoreTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_continuous_score_reuses_clips_across_topics(self):
        with tempfile.TemporaryDirectory() as tmp, patch("creator_studio.engine.speak",voice_fixture), \
             patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_SCHEMATIC_3D":"0","CREATOR_LOCAL_MUSIC":""}):
            root=Path(tmp)
            for i,(title,script) in enumerate(CASES):
                with self.subTest(title=title):
                    work=root/str(i)
                    opts={"format":"landscape" if i!=1 else "vertical"}
                    plan=plan_script(title,script,**opts)
                    before=produce_script(title,script,work,**opts)
                    old=before["preview"]
                    self.assertEqual(before["status"],"preview_ready")
                    self.assertEqual(len(old["clips"]),3)
                    self.assertEqual(old["assembly"],"stream_copy")
                    self.assertNotIn("soundtrack",old)
                    scored=produce_script(title,script,work,original_score=True,**opts)
                    new=scored["preview"]
                    self.assertEqual(scored["status"],"preview_ready")
                    self.assertEqual(scored["new_renders"],0)
                    self.assertEqual(scored["selected_versions"],before["selected_versions"])
                    self.assertEqual(new["assembly"],"video_stream_copy_audio_mix")
                    self.assertEqual(new["review_status"],"draft_not_approved")
                    self.assertFalse(scored["published"])
                    self.assertFalse(new["editorially_verified"])
                    self.assertEqual(new["clips"],old["clips"])
                    info=new["soundtrack"]
                    self.assertEqual(info["music_credit"]["license"],"original")
                    self.assertTrue(info["video_stream_preserved"])
                    self.assertTrue(info["audio_after"]["passes"])
                    self.assertEqual(info["video_timing_before"]["frames"],info["video_timing_after"]["frames"])
                    self.assertAlmostEqual(info["video_timing_before"]["duration_seconds"],
                                           info["video_timing_after"]["duration_seconds"],delta=1/30)
                    self.assertFalse(info["editorial_audio_verified"])
                    self.assertFalse(info["looped"])
                    base=work/before["preview_path"]
                    finished=work/scored["preview_path"]
                    self.assertEqual(video_stream_sha256(base),video_stream_sha256(finished))
                    self.assertEqual(base.with_name("captions.srt").read_bytes(),
                                     finished.with_name("captions.srt").read_bytes())
                    self.assertAlmostEqual(old["quality"]["duration"],new["quality"]["duration"],delta=.10)
                    self.assertNotEqual(old["video_sha256"],new["video_sha256"])
                    run(["ffmpeg","-v","error","-xerror","-i",str(finished),"-f","null","-"])
                    for cut in [c["start_seconds"] for c in new["clips"][1:]]:
                        base_energy=score_energy=0.
                        for offset in (-.32,.32):
                            a=low_band_rms(base,cut+offset)
                            b=low_band_rms(finished,cut+offset)
                            self.assertGreater(b,a*1.02)
                            base_energy+=a
                            score_energy+=b
                            print(title,"boundary",round(cut,2),"offset",offset,
                                  "low-band RMS",round(a,2),"->",round(b,2),flush=True)
                        self.assertGreater(score_energy,base_energy*1.20)
                    self.assertFalse(list(work.rglob("approval.json")))
                    self.assertFalse(list(work.rglob("ambient.wav")))
                    with self.assertRaisesRegex(ValueError,"not approved"):
                        assemble_approved(plan,work,scored["selected_versions"],original_score=True)
                    if i==0:
                        existing=set((work/"previews").iterdir())
                        with patch("creator_studio.audio_mix.finish_original_score",side_effect=RuntimeError("failed score")):
                            with self.assertRaisesRegex(RuntimeError,"failed score"):
                                assemble_preview(plan,work,scored["selected_versions"],original_score=True)
                        self.assertEqual(set((work/"previews").iterdir()),existing)
                        for scene,version in scored["selected_versions"].items():
                            approve_clip(work,scene,version)
                        release=assemble_approved(plan,work,scored["selected_versions"],original_score=True)
                        self.assertEqual(release["review_status"],"operator_approved")
                        self.assertFalse(release["editorially_verified"])
                        self.assertEqual(release["soundtrack"]["video_stream_sha256"],
                                         info["video_stream_sha256"])

    def test_invalid_choice_does_not_start_render(self):
        with tempfile.TemporaryDirectory() as tmp, patch(
                "creator_studio.production.improve_clip") as render:
            with self.assertRaisesRegex(ValueError,"boolean"):
                produce_script(*CASES[0],tmp,original_score="yes")
            render.assert_not_called()
