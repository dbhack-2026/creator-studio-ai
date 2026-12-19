"""Real AAC exports, not mocks of loudnorm acceptance."""
import hashlib
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from creator_studio.audio_mix import MASTER_FILTER, mix_filter
from creator_studio.quality import inspect_audio, master_export_audio


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class AudioMasteringTests(unittest.TestCase):
    def fixture(self, folder, audio, *, normalized=False):
        path = folder / "source.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                        "-i", "testsrc2=s=64x96:r=30:d=4", "-f", "lavfi",
                        "-i", audio, *(['-af', MASTER_FILTER] if normalized else []),
                        "-c:v", "libx264", "-threads", "1", "-c:a", "aac",
                        "-ar", "48000", "-t", "4", str(path)], check=True, timeout=30)
        return path

    def video_hash(self, path):
        return subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path),
                                        "-map", "0:v:0", "-c:v", "copy", "-f", "hash",
                                        "-hash", "sha256", "-"], timeout=30)

    def test_real_loud_and_quiet_exports_corrected_without_video_reencode(self):
        for expression in ("sine=frequency=440:duration=4,volume=7.9",
                           "sine=frequency=440:duration=4,volume=0.08"):
            with self.subTest(expression=expression), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                path = self.fixture(root, expression)
                before = inspect_audio(path)
                self.assertFalse(before["passes"])
                video = self.video_hash(path)
                result = master_export_audio(path,64,96)
                self.assertEqual(result["status"], "corrected", result)
                self.assertTrue(inspect_audio(path)["passes"])
                self.assertEqual(video, self.video_hash(path))
                self.assertEqual(list(root.iterdir()), [path])

    def test_peak_only_failure_corrected(self):
        # A brief transient over the gate with otherwise acceptable loudness.
        with tempfile.TemporaryDirectory() as temp:
            path = self.fixture(Path(temp),
                r"aevalsrc=if(between(t\,1\,1.04)\,0.999*sin(2*PI*1000*t)\,0.17*sin(2*PI*440*t)):s=48000:d=4")
            before = inspect_audio(path)
            self.assertTrue(-20 <= before["integrated_lufs"] <= -12, before)
            self.assertGreater(before["true_peak_dbtp"], -0.5)
            video = self.video_hash(path)
            result = master_export_audio(path,64,96)
            self.assertEqual(result["status"], "corrected", result)
            self.assertTrue(inspect_audio(path)["passes"])
            self.assertEqual(video, self.video_hash(path))

    def test_failed_correction_keeps_original(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = self.fixture(root, "sine=frequency=440:duration=4,volume=7.9")
            original = path.read_bytes()
            bad = inspect_audio(path)
            self.assertFalse(bad["passes"])
            with patch("creator_studio.quality.inspect_audio", return_value=bad):
                result = master_export_audio(path,64,96)
            self.assertEqual(result["status"], "correction_rejected")
            self.assertTrue(result["attempted"])
            self.assertFalse(result["after"]["passes"])
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(root.iterdir()), [path])

    def test_valid_export_is_unchanged(self):
        with tempfile.TemporaryDirectory() as temp:
            path = self.fixture(Path(temp), "sine=frequency=440:duration=4", normalized=True)
            self.assertTrue(inspect_audio(path)["passes"])
            before = hashlib.sha256(path.read_bytes()).hexdigest()
            result = master_export_audio(path,64,96)
            self.assertEqual(result["status"], "passed")
            self.assertFalse(result["attempted"])
            self.assertEqual(before, hashlib.sha256(path.read_bytes()).hexdigest())

    def test_silence_not_promoted(self):
        with tempfile.TemporaryDirectory() as temp:
            path = self.fixture(Path(temp), "anullsrc=r=48000:cl=mono:d=4")
            before = path.read_bytes()
            result = master_export_audio(path,64,96)
            self.assertEqual(result["status"], "unrepairable")
            self.assertFalse(result["after"]["passes"])
            self.assertEqual(path.read_bytes(), before)

    def test_ducked_mix_actual_aac_has_headroom(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"mix.mp4"
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i",
                            "sine=frequency=440:duration=4,volume=6",
                            "-f","lavfi","-i","sine=frequency=220:duration=4",
                            "-filter_complex",mix_filter(4),"-map","[out]",
                            "-c:a","aac","-ar","48000",str(path)],
                           check=True,timeout=30)
            result = inspect_audio(path)
            self.assertTrue(result["passes"],result)


if __name__ == "__main__":
    unittest.main()
