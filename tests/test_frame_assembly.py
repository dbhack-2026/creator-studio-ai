import hashlib
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from array import array

from creator_studio.frame_assembly import assemble, _fit_pcm, _check_clock, measure
from creator_studio.assembly_direction import FRAME_LOCKED, validate_style

class FrameAssemblyTests(unittest.TestCase):
    def test_pcm_fit_bounded_and_declick(self):
        target=4800
        pcm=array("h",[1000]*target+[0]*256).tobytes()
        result,evidence=_fit_pcm(pcm,target,True,True)
        samples=array("h");samples.frombytes(result)
        self.assertEqual(len(samples),target)
        self.assertEqual((samples[0],samples[-1]),(0,0))
        self.assertEqual(samples[500],1000)
        self.assertEqual(evidence["trimmed_quiet_tail_samples"],256)
        with self.assertRaisesRegex(ValueError,"audibly"):
            _fit_pcm(array("h",[8000]*(target+100)).tobytes(),target,False,False)
        with self.assertRaisesRegex(ValueError,"100 ms"):
            _fit_pcm(b"",target+1,False,False)

    def test_real_independent_aac_clips_and_non_round_frame_counts(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);paths=[];counts=[61,74,65]
            for i,count in enumerate(counts):
                p=root/f"input-{i}.mp4"
                subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i",f"testsrc2=size=160x90:rate=30:duration={count/30}",
                    "-f","lavfi","-i",f"sine=frequency={440+i*110}:sample_rate=48000:duration={count/30}",
                    "-af",f"afade=t=out:st={count/30-.1}:d=0.1,atrim=end_sample={count*1600}",
                    "-frames:v",str(count),"-c:v","libx264","-threads","1","-c:a","aac","-movie_timescale","48000",str(p)],check=True)
                paths.append(p)
            hashes=[hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
            out=root/"result.mp4"
            r=assemble(paths,out,160,90,counts)
            self.assertEqual(r["clock"]["frames"],sum(counts))
            self.assertEqual(r["clock"]["audio_samples"],sum(counts)*1600)
            self.assertTrue(r["clock"]["video_packet_clock_verified"])
            self.assertEqual([c["start_frame"] for c in r["clips"]],[0,61,135])
            self.assertTrue(r["audio_after"]["passes"])
            self.assertEqual([hashlib.sha256(p.read_bytes()).hexdigest() for p in paths],hashes)
            self.assertEqual(_check_clock(out,sum(counts),160,90),r["clock"])
            with self.assertRaises(ValueError):assemble(paths,root/"bad.mp4",160,90,[60,74,65])
            self.assertFalse((root/"bad.mp4").exists())

    def test_leading_picture_gap_preserves_audible_narration(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            source=root/"offset.mp4"
            subprocess.run(["ffmpeg","-v","error","-itsoffset","0.033333","-f","lavfi","-i","testsrc2=size=160x90:rate=30:duration=2",
                "-f","lavfi","-i","sine=frequency=440:sample_rate=48000:duration=2.033333",
                "-map","0:v","-map","1:a","-c:v","libx264","-threads","1","-c:a","aac",
                "-movie_timescale","48000","-fps_mode","passthrough",str(source)],check=True)
            self.assertEqual(measure(source),61)
            out=root/"offset-assembled.mp4"
            r=assemble([source],out,160,90,[61])
            self.assertEqual(r["clips"][0]["leading_hold_frames"],1)
            self.assertEqual(r["clips"][0]["trimmed_quiet_tail_samples"],0)
            self.assertEqual(r["clock"]["audio_samples"],97600)

    def test_cloud_policy(self):
        with patch.dict(os.environ,{"CREATOR_CLOUD":"1"}):
            with self.assertRaisesRegex(ValueError,"local-only"):validate_style(FRAME_LOCKED)
