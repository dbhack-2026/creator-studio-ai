"""Cross-topic decoded exports for lazy retry after rejected video candidates."""
import hashlib
import json
import os
import shutil
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import quote

from creator_studio import commons_reference
from creator_studio.engine import render
from test_frame_motion import render_fixture
from test_web_handoff import tone


class Response:
    def __init__(self, data, mime="application/json"):
        self.data = data
        self.status_code = 200
        self.headers = {"Content-Type": mime, "Content-Length": str(len(data))}
    def __enter__(self):
        return self
    def __exit__(self, *args):
        pass
    def iter_content(self, size):
        for offset in range(0, len(self.data), size):
            yield self.data[offset:offset + size]


def page(query, suffix, data):
    filename = f"{query.replace(' ', '_')}_{suffix}.mp4"
    shard = hashlib.md5(filename.encode(), usedforsecurity=False).hexdigest()[:2]
    url = f"https://upload.wikimedia.org/wikipedia/commons/{shard[0]}/{shard}/{quote(filename)}"
    source = f"https://commons.wikimedia.org/wiki/File:{quote(filename)}"
    metadata = {"title": "File:" + filename.replace("_", " "), "ns": 6,
                "imageinfo": [{"url": url, "descriptionurl": source,
                    "mime": "video/mp4", "width": 640, "height": 640,
                    "size": len(data), "sha1": hashlib.sha1(data).hexdigest(),
                    "extmetadata": {"Artist": {"value": "Synthetic test fixture"},
                       "LicenseUrl": {"value": "https://creativecommons.org/licenses/by/4.0/"},
                       "ImageDescription": {"value": query}}}]}
    return url, metadata


class SearchRetryTests(unittest.TestCase):
    def test_budget_and_lazy_retry(self):
        search = commons_reference.VerifiedVideoSearch()
        search.remaining = 2
        with patch.object(search, "_discover", return_value=[{}]) as discover:
            text = "Trains cross steep slopes."
            search.discover("railway", text, defer_retry=True)
            discover.reset_mock()
            self.assertEqual(search.retry("railway", text, future_shots=2), [])
            discover.assert_not_called()
            search.discover("railway", text, defer_retry=True)
            discover.reset_mock()
            search.retry("railway", text, future_shots=1)
            self.assertEqual(discover.call_args.args, ("railway", text,
                                                      "railway trains cross", "railway"))
            discover.reset_mock()
            self.assertEqual(search.retry("railway", text), [])
            discover.assert_not_called()
            search.discover("railway moves context", text, subject="railway",
                            action="moves", setting="context", defer_retry=True)
            search.retry("railway moves context", text, subject="railway",
                         action="moves", setting="context")
            self.assertEqual(discover.call_args.args[2:], ("railway", "railway"))
            discover.return_value = []
            search.discover("railway", text, defer_retry=True)
            discover.reset_mock()
            self.assertEqual(search.retry("railway", text), [])
            discover.assert_not_called()

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg required')
    def test_actual_retry_cross_topic(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for i, query in enumerate(("battery technology", "volcanic eruption", "mountain railway")):
                with self.subTest(query=query):
                    media = root / str(i)
                    media.mkdir()
                    pairs = []
                    for mode in ("static", "subject"):
                        raw = media / (mode + "-raw.mp4")
                        clip = media / (mode + ".mp4")
                        render_fixture(raw, i, mode)
                        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-vf",
                                        "scale=640:640", "-c:v", "libx264", "-threads", "1",
                                        str(clip)], check=True, timeout=30)
                        data = clip.read_bytes()
                        url, metadata = page(query, mode, data)
                        pairs.append((url, metadata, data))
                    narration = query + " moves through a changing environment."
                    spec = {"title": query, "format": "landscape", "stock": True,
                            "scenes": [{"query": query, "heading": query, "narration": narration}]}
                    env = {"CREATOR_CLOUD": "0", "CREATOR_COMMONS": "1", "CREATOR_ARCHIVE": "0",
                           "CREATOR_OPENVERSE": "0", "CREATOR_LOCAL_MEDIA": "", "CREATOR_STUDIO_MEDIA": "",
                           "CREATOR_SEMANTIC_MODEL": "fixture", "CREATOR_COMMONS_VERIFIED_SEARCH": "1",
                           "CREATOR_COMMONS_LICENSE_DISCOVERY": "0", "CREATOR_WEB_HANDOFF": "",
                           "CREATOR_MOTION_SELECTION": "0"}
                    def execute(name, mode):
                        searches = []
                        def request(url, **kwargs):
                            if url == commons_reference.API:
                                searches.append(kwargs["params"]["gsrsearch"])
                                index = 0 if len(searches) == 1 and mode != "first_good" else 1
                                return Response(json.dumps({"query": {"pages": [pairs[index][1]]}}).encode())
                            for source, _, data in pairs:
                                if source == url:
                                    return Response(data, "video/mp4")
                            raise AssertionError("Unexpected network request")
                        # Test-only pixel discriminator, deliberately not a semantic model.
                        # Static frames have no bright moving object; narration negative
                        # is independently rejected even on the moving fixture.
                        def score(image, text):
                            bright = sum(image.convert("L").histogram()[200:])
                            return .5 if bright > 100 and not (mode == "negative" and text == narration) else .1
                        with patch.dict(os.environ, env), patch("creator_studio.engine.speak", tone), \
                             patch("creator_studio.engine.SemanticVerifier") as verifier, \
                             patch("creator_studio.commons_reference.requests.get", side_effect=request), \
                             patch("creator_studio.engine.search_stock", return_value=[]), \
                             patch("creator_studio.engine.pexels.discover", return_value=[]), \
                             patch("creator_studio.engine.commons.discover", return_value=[]):
                            verifier.return_value.score.side_effect = score
                            if mode == "baseline":
                                with patch.object(commons_reference.VerifiedVideoSearch, "retry", return_value=[]):
                                    report = render(spec, media / name, 360)
                            else:
                                report = render(spec, media / name, 360)
                        subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i",
                                        str(media / name / "final.mp4"), "-f", "null", "-"], check=True, timeout=30)
                        return report, searches
                    before, bq = execute("before", "baseline")
                    after, aq = execute("after", "retry")
                    negative, nq = execute("negative", "negative")
                    first_good, fq = execute("first-good", "first_good")
                    self.assertEqual(len(bq), 1)
                    self.assertEqual(len(aq), 2)
                    self.assertNotEqual(aq[0], aq[1])
                    self.assertEqual(len(nq), 2)
                    self.assertEqual(len(fq), 1)
                    self.assertFalse(before["credits"])
                    self.assertFalse(negative["credits"])
                    selected = after["visual_sources"][0]
                    self.assertEqual(selected["asset_sha256"], hashlib.sha256(pairs[1][2]).hexdigest())
                    self.assertEqual(selected["discovery_category"], "verified_search_retry")
                    self.assertEqual(len(first_good["credits"]), 1)
                    b = before["frame_motion_review"]["candidate_seconds"]
                    a = after["frame_motion_review"]["candidate_seconds"]
                    self.assertGreater(a, b)
                    self.assertAlmostEqual(before["duration"], after["duration"], delta=.1)
                    print(query, "searches", len(bq), "->", len(aq), "decoded motion", b, "->", a, flush=True)
