"""Offline capability, provenance, crop and Archive security regressions."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
import json

from PIL import Image
from creator_studio import archive_media
from creator_studio.visual_plan import capabilities, discovery_queries, selection_evidence
from creator_studio.engine import iter_stock_candidates, verification_crop, select_stock
from creator_studio.local_media import local_candidates
from creator_studio.planner import plan_story


TOPICS = [
    ("smart glasses", "Hands-free navigation uses a wearable display.", "drinking glasses"),
    ("volcanic eruption", "Lava flows down the slope as pressure builds.", "volcanic resort"),
    ("mountain railway", "Trains climb steep valleys on curved tracks.", "mountain hotel"),
]


class VisualPlanTests(TestCase):
    def verify_topic(self, subject, narration, bad):
        cb = {name: Mock(return_value=[]) for name in
              ("pexels_video", "pexels_photo", "commons_video", "commons_photo",
               "archive_video", "openverse_photo", "studio", "local")}
        primary = dict(subject=subject, narration=narration, orientation="portrait",
                       cloud=False, semantic=True, enabled={"commons", "openverse", "archive"})
        plan = capabilities(**primary, **cb)
        self.assertEqual([(p.name, p.kind) for p in plan[:3]], [
            ("pexels", "video"), ("commons", "video"), ("archive", "video")])
        self.assertLessEqual(len(plan), 11)
        self.assertFalse(any(v.called for v in cb.values()))
        cb["archive_video"].return_value = [{"url": "archive", "duration": 8}]
        iterator = iter_stock_candidates([p.discover for p in plan], set(), 4)
        self.assertEqual(next(iterator)["url"], "archive")
        cb["archive_video"].assert_called_once_with(subject)
        self.assertFalse(cb["studio"].called)
        cloud = capabilities(**{**primary, "cloud": True}, **cb)
        self.assertEqual([(p.name, p.kind) for p in cloud], [("pexels", "video")])

        queries = discovery_queries(subject, narration)
        self.assertEqual(queries[0], subject)
        self.assertTrue(all(q.startswith(subject) and len(q) <= 120 for q in queries))
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "good.png").touch()
            (root / "bad.png").touch()
            base = {"license": "original", "photographer": "Artist"}
            (root / "manifest.json").write_text(json.dumps([
                {**base, "source": "good", "file": "good.png", "tags": subject, "composition_id": "detail"},
                {**base, "source": "bad", "file": "bad.png", "tags": bad}]))
            matches = local_candidates(root, subject)
            self.assertEqual([m["source"] for m in matches], ["good"])
            evidence = selection_evidence(matches[0])
            self.assertEqual(evidence["composition_id"], "detail")
            self.assertEqual(evidence["composition_method"], "declared_asset_metadata")
            self.assertEqual(evidence["asset_source"], "good")
        draft = plan_story(subject, [narration], ["https://example.org/source"])
        self.assertEqual(draft["project"]["scenes"][1]["source_url"], "https://example.org/source")
        self.assertFalse(draft["metadata"]["research_verified"])
        self.assertNotIn("future technology", draft["metadata"]["keywords"])

    def test_technology(self):
        self.verify_topic(*TOPICS[0])

    def test_science(self):
        self.verify_topic(*TOPICS[1])

    def test_travel(self):
        self.verify_topic(*TOPICS[2])

    def test_crop_excludes_discarded_edges(self):
        im = Image.new("RGB", (900, 300), "red")
        im.paste("blue", (366, 0, 534, 300))
        crop = verification_crop(im, 1080, 1920)
        self.assertEqual(crop.size, (360, 640))
        self.assertEqual(crop.getpixel((180, 300)), (0, 0, 255))
        self.assertLess(crop.getpixel((2, 300))[0], 10)
        self.assertIsNone(selection_evidence({"provider": "archive", "license": "CC0"})["composition_id"])
        self.assertEqual(selection_evidence(None, fallback_style="orbit")["composition_method"], "declared_placeholder_style")

    def test_distinct_composition_preferred_without_sacrificing_duration(self):
        items = [{"url": "repeat", "duration": 8, "composition_id": "detail"},
                 {"url": "different", "duration": 8, "composition_id": "wide"},
                 {"url": "short", "duration": 1, "composition_id": "context"}]
        self.assertEqual([item["url"] for item in select_stock(items, set(), 4, "detail")],
                         ["different", "repeat", "short"])
        self.assertEqual(select_stock(items[:1], set(), 4, "detail"), items[:1])

    def test_unavailable_provider_falls_back(self):
        cb = {name: Mock(return_value=[]) for name in
              ("pexels_video", "pexels_photo", "commons_video", "commons_photo",
               "archive_video", "openverse_photo", "studio", "local")}
        cb["archive_video"].side_effect = OSError
        cb["local"].return_value = [{"url": "original"}]
        plan = capabilities(subject="mountain railway", narration="A rail journey.",
                            orientation="portrait", cloud=False, semantic=True,
                            enabled={"commons", "archive", "openverse"}, **cb)
        self.assertEqual(list(iter_stock_candidates([p.discover for p in plan], set(), 4)),
                         [{"url": "original"}])


def response(status, headers=None, data=b"clip"):
    r = Mock(status_code=status, headers=headers or {})
    r.__enter__ = Mock(return_value=r)
    r.__exit__ = Mock(return_value=False)
    r.iter_content.return_value = [data]
    return r


class ArchiveSecurityTests(TestCase):
    def test_cdn_redirect_same_identity(self):
        first = response(302, {"Location": "https://ia801234.us.archive.org/12/items/example/demo%20clip.mp4"})
        last = response(200, {"Content-Type": "video/mp4", "Content-Length": "4"})
        get = Mock(side_effect=[first, last])
        with TemporaryDirectory() as tmp, patch.object(archive_media.requests, "get", get):
            target = Path(tmp) / "clip.mp4"
            archive_media.download("https://archive.org/download/example/demo%20clip.mp4", target)
            self.assertEqual(target.read_bytes(), b"clip")
        self.assertEqual(get.call_count, 2)
        self.assertTrue(all(call.kwargs["allow_redirects"] is False for call in get.call_args_list))

    def test_redirect_denied_before_second_request(self):
        locations = [
            "https://ia801234.us.archive.org.evil.test/12/items/example/clip.mp4",
            "http://ia801234.us.archive.org/12/items/example/clip.mp4",
            "https://ia801234.us.archive.org/12/items/other/clip.mp4",
            "https://ia801234.us.archive.org/12/items/example/other.mp4",
            "https://ia801234.us.archive.org/12/items/example/clip.mp4?x=1",
            "https://ia801234.us.archive.org/12/items/example/%2e%2e%2fclip.mp4",
            "https://ia801234.us.archive.org:443/12/items/example/clip.mp4",
            "https://archive.org@evil.test/download/example/clip.mp4",
        ]
        for location in locations:
            with self.subTest(location=location), TemporaryDirectory() as tmp:
                get = Mock(return_value=response(302, {"Location": location}))
                with patch.object(archive_media.requests, "get", get):
                    target = Path(tmp) / "clip.mp4"
                    with self.assertRaises(ValueError):
                        archive_media.download("https://archive.org/download/example/clip.mp4", target)
                    self.assertEqual(get.call_count, 1)
                    self.assertFalse(target.exists())

    def test_redirect_limit_and_oversize(self):
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "clip.mp4"
            get = Mock(return_value=response(302, {"Location": "https://ia801234.us.archive.org/12/items/example/clip.mp4"}))
            with patch.object(archive_media.requests, "get", get):
                with self.assertRaises(ValueError):
                    archive_media.download("https://archive.org/download/example/clip.mp4", target)
                self.assertEqual(get.call_count, archive_media.MAX_REDIRECTS + 1)
            with patch.object(archive_media, "MAX_BYTES", 3), patch.object(
                    archive_media.requests, "get", return_value=response(200, {"Content-Type": "video/mp4"}, b"1234")):
                with self.assertRaises(ValueError):
                    archive_media.download("https://archive.org/download/example/clip.mp4", target)
                self.assertFalse(target.exists())

    def test_discovery_different_word_order_and_license(self):
        for subject, _, _ in TOPICS:
            with self.subTest(subject=subject):
                search = Mock(status_code=200)
                search.json.return_value = {"response": {"docs": [{"identifier": "example"}]}}
                metadata = Mock(status_code=200)
                data = {"metadata": {"title": " ".join(reversed(subject.split())),
                                     "creator": "Author",
                                     "licenseurl": "https://creativecommons.org/licenses/by/4.0/"},
                        "files": [{"name": "clip.mp4", "size": "10000"}]}
                metadata.json.return_value = data
                with patch.object(archive_media.requests, "get", side_effect=[search, metadata]) as get:
                    self.assertEqual(archive_media.discover(subject)[0]["provider"], "archive")
                    self.assertTrue(all('title:"' + word + '"' in get.call_args_list[0].kwargs["params"]["q"]
                                        for word in subject.split()))
                data["metadata"]["licenseurl"] = "https://example.org/unknown"
                with patch.object(archive_media.requests, "get", side_effect=[search, metadata]):
                    self.assertEqual(archive_media.discover(subject), [])


class ContextRankingTests(TestCase):
    def test_narration_specific_ranking(self):
        from creator_studio.visual_plan import contextual_rank
        for subject, context, wrong in [
            ("smart glasses", "navigation display", "drinking glasses"),
            ("volcanic eruption", "lava flows", "volcanic resort"),
            ("mountain railway", "curved tracks", "mountain hotel"),
        ]:
            with self.subTest(subject=subject):
                good = {"title": subject + " " + context}
                generic = {"title": subject}
                bad = {"title": wrong}
                self.assertEqual(contextual_rank([bad, generic, good], subject, context),
                                 [good, generic, bad])
