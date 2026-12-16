from unittest import TestCase
from creator_studio.web_media import extract_references

class WebMediaTests(TestCase):
    def test_topics(self):
        for subject in ("smart glasses", "volcanic eruption", "mountain railway"):
            with self.subTest(subject=subject):
                items = extract_references("https://example.org/article",
                    f'<img src="/photo.jpg" alt="{subject}">'
                    '<meta property="og:image" content="/photo.jpg">'
                    '<video src="/clip.mp4"></video>')
                self.assertEqual(len(items), 2)
                self.assertEqual(items[0]["title"], subject)
                self.assertEqual(items[1]["kind"], "video")
                self.assertTrue(all(x["reference_only"] for x in items))
                self.assertTrue(all(x["license"] is None for x in items))

    def test_invalid_urls(self):
        items = extract_references("https://example.org/",
            '<img src="http://example.org/x"><img src="javascript:alert(1)">'
            '<img src="https://user@example.org/x"><img src="data:image/png;base64,AA">')
        self.assertEqual(items, [])

    def test_bound(self):
        self.assertEqual(len(extract_references("https://example.org/",
            "".join(f'<img src="/{i}.jpg">' for i in range(100)))), 40)
