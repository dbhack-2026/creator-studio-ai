"""Existing TTS adapter integration with sample-count measured visual beats."""
import os
import shutil
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from creator_studio import speech_beats
from creator_studio.detail_cut import cut_plan
from creator_studio.engine import run, speak
from creator_studio.clips import _input
from creator_studio.planner import plan_script
from creator_studio.production import produce_script
from test_measured_visual_beats import speech_fixture, frame, mad


class SpeechBeatTests(unittest.TestCase):
    def test_conservative_clause_planning(self):
        for text, count in (
            ("First heat water, then steam rises.", 2),
            ("First mix flour, then knead dough, finally let it rise.", 3),
            ("A wide view shows the rotor, a close-up highlights the detail.", 2),
            ("The water freezes slowly; the crystals grow larger.", 2),
            ("Red, green, and blue light mix.", 0),
            ("First heat, then wait a moment.", 0),
            ("First stir food, then heat food, next cool food, finally serve food.", 0),
            ("No wide view is shown, a close-up highlights the detail.", 0),
            ("The rotor moves and stops.", 0),
        ):
            with self.subTest(text=text):
                parts = speech_beats.plan_beats(text)
                self.assertEqual(len(parts), count)
                if parts:
                    self.assertEqual(" ".join(parts), text)

    def test_exact_pcm_and_atomic_failure(self):
        text = "A wide view shows the rotor, a close-up highlights the detail."
        left, right = speech_beats.plan_beats(text)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            original = root / "original.wav"
            # Reuse the existing controlled audio fixture; no new voice model.
            speech_fixture(text, original)
            with wave.open(str(original), "rb") as source:
                params = source.getparams()
                raw = source.readframes(source.getnframes())
            split = 3 * params.framerate * 2
            def callback(phrase, path):
                with wave.open(str(path), "wb") as target:
                    target.setparams(params)
                    target.writeframes(raw[:split] if phrase == left else raw[split:])
            output = root / "output.wav"
            timings, evidence = speech_beats.synthesize(text, output, callback)
            self.assertEqual(timings, [(left, 3.), (right, 1.)])
            self.assertEqual(evidence["method"], "measured_independent_clause_pcm")
            self.assertFalse(evidence["word_alignment_verified"])
            with wave.open(str(output), "rb") as joined:
                self.assertEqual(joined.readframes(joined.getnframes()), raw)
            # A long enough pair can drive the existing cut path.
            self.assertEqual(cut_plan(text, [(left, 3.), (right, 4.)], 7.)["cut_seconds"], 3.)
            before = output.read_bytes()
            def invalid(phrase, path):
                if phrase == left:
                    callback(phrase, path)
                else:
                    path.write_bytes(b"invalid")
            timing, status = speech_beats.synthesize(text, output, invalid)
            self.assertIsNone(timing)
            self.assertEqual(status["reason"], "clause_synthesis_unavailable")
            self.assertEqual(output.read_bytes(), before)
            self.assertEqual(sorted(p.name for p in root.iterdir()), ["original.wav", "output.wav"])

    def test_profile_changes_only_eligible_clip_fingerprints(self):
        plan = plan_script("Water", "First heat water, then steam rises. Water freezes on cold surfaces.")
        with patch.dict(os.environ, {"CREATOR_MEASURED_BEATS": "0", "CREATOR_CLOUD": "0"}):
            old = [_input(plan, scene["scene_id"], 360)[1] for scene in plan["scenes"]]
        with patch.dict(os.environ, {"CREATOR_MEASURED_BEATS": "1", "CREATOR_CLOUD": "0"}):
            new = [_input(plan, scene["scene_id"], 360)[1] for scene in plan["scenes"]]
        self.assertNotEqual(old[0], new[0])
        self.assertEqual(old[1:], new[1:])
        with patch.dict(os.environ, {"CREATOR_MEASURED_BEATS": "1", "CREATOR_CLOUD": "1"}):
            self.assertFalse(speech_beats.enabled(plan["scenes"][0]))

    def test_script_preserves_long_clause_pair_and_directs_labels(self):
        script = "First mix the flour and warm water until it forms a rough dough, then knead the mixture until it becomes smooth and elastic."
        with patch.dict(os.environ, {"CREATOR_MEASURED_BEATS": "0", "CREATOR_CLOUD": "0"}):
            baseline = plan_script("Bread", script)
        with patch.dict(os.environ, {"CREATOR_MEASURED_BEATS": "1", "CREATOR_CLOUD": "0"}):
            directed = plan_script("Bread", script)
        self.assertGreater(len(baseline["scenes"]), 1)
        self.assertEqual(len(directed["scenes"]), 1)
        scene = directed["scenes"][0]
        self.assertEqual(scene["narration"], script)
        self.assertEqual(scene["graphic"]["labels"], ["First mix the flour and", "then knead the mixture until"])
        self.assertEqual(scene["graphic"]["motion"], "stage_progression")

    @unittest.skipUnless(shutil.which("espeak-ng") or shutil.which("espeak"), "local eSpeak unavailable")
    def test_installed_espeak_adapter(self):
        text = "First heat the water, then observe the rising steam."
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "actual.wav"
            timings, evidence = speech_beats.synthesize(
                text, output, lambda phrase, path: speak(phrase, path, "espeak", "bm_george"))
            self.assertEqual(evidence["method"], "measured_independent_clause_pcm")
            self.assertEqual(" ".join(phrase for phrase, _ in timings), text)
            with wave.open(str(output), "rb") as wav:
                self.assertAlmostEqual(sum(seconds for _, seconds in timings),
                                       wav.getnframes() / wav.getframerate(), places=6)

    def test_actual_script_to_preview_and_whole_scene_fallback(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for title, text in (
                ("Water", "First heat water, then steam rises."),
                ("Garden", "First plant seeds, then roots grow."),
            ):
                source = root / f"{title}.wav"
                speech_fixture(text, source)
                with wave.open(str(source), "rb") as wav:
                    params = wav.getparams()
                    pcm = wav.readframes(wav.getnframes())
                split = 3 * params.framerate * 2
                left, right = speech_beats.plan_beats(text)
                exports = {}
                env = {"CREATOR_CLOUD": "0",
                       "CREATOR_LOCAL_MUSIC": "", "CREATOR_SCHEMATIC_3D": "0"}
                for mode in ("baseline", "measured", "failed"):
                    calls = []
                    def backend(phrase, path, *args, **kwargs):
                        calls.append(phrase)
                        if phrase == text:
                            shutil.copyfile(source, path)
                            return []
                        if mode == "failed" and phrase == right:
                            raise RuntimeError("fixture beat synthesis failed")
                        with wave.open(str(path), "wb") as wav:
                            wav.setparams(params)
                            wav.writeframes(pcm[:split] if phrase == left else pcm[split:])
                        return []
                    work = root / f"{title}-{mode}"
                    with patch.dict(os.environ, {**env, "CREATOR_MEASURED_BEATS": "0" if mode == "baseline" else "1"}), \
                         patch("creator_studio.engine.speak", side_effect=backend):
                        report = produce_script(title, text, work, format="landscape")
                    self.assertEqual(report["status"], "preview_ready")
                    self.assertEqual(report["new_renders"], 1)
                    export = report["preview"]
                    self.assertFalse(export["editorially_verified"])
                    self.assertEqual(export["caption_audit"]["status"], "measured")
                    visual = export["clips"][0]["visual_source"]
                    starts = visual["graphic_beat_schedule"]["starts_seconds"]
                    self.assertEqual(starts, [0., 3. if mode == "measured" else 2.])
                    if mode != "baseline":
                        self.assertEqual(visual["speech_beat_evidence"]["method"],
                                         "measured_independent_clause_pcm" if mode == "measured" else "unchanged")
                    self.assertEqual(calls, [text] if mode == "baseline" else
                                     [left, right] + ([text] if mode == "failed" else []))
                    video = work / report["preview_path"]
                    run(["ffmpeg", "-v", "error", "-xerror", "-i", str(video), "-f", "null", "-"])
                    audio_hash = run(["ffmpeg","-v","error","-i",str(video),"-map","0:a:0",
                                      "-c:a","pcm_s16le","-f","hash","-hash","sha256","-"]).strip()
                    self.assertFalse(list(work.rglob("speech-beats-*")))
                    exports[mode] = (video, audio_hash, export["quality"]["duration"])
                baseline, measured, failed = (exports[k] for k in ("baseline", "measured", "failed"))
                for item in (measured, failed):
                    self.assertEqual(item[1], baseline[1])
                    self.assertAlmostEqual(item[2], baseline[2], delta=.05)
                region = (70,95,570,230)
                delta = mad(frame(baseline[0], 2.65), frame(measured[0], 2.65), region)
                settled = mad(frame(baseline[0], 3.75), frame(measured[0], 3.75), region)
                reverted = mad(frame(baseline[0], 2.65), frame(failed[0], 2.65), region)
                print(title, "mid-beat/settled/fallback RGB MAD", round(delta,2), round(settled,2), round(reverted,2), flush=True)
                self.assertGreater(delta, 2.)
                self.assertLess(settled, delta)
                self.assertLess(reverted, .5)
