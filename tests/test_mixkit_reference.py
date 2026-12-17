import hashlib
import io
import tempfile
import time
import unittest
from email.message import Message
from pathlib import Path
from unittest.mock import patch

from creator_studio import mixkit_reference as m, web_handoff as h


def reviewed(i, query, narration):
    return dict(status="reviewed_reference", restrictions_cleared=True,
                license=m.LICENSE, license_url=m.LICENSE_URL,
                source=f"https://mixkit.co/free-stock-video/subject-{i}/", query=query,
                narration=narration, creator="Provider", title=query)


def page(i):
    return f'<a href="/license/#videoFree" data-license="videoFree">{m.LICENSE}</a><input type="radio" value="/free-stock-video/download/{i}/?context=sidebar&amp;type=1080p">'.encode()


def modal(i):
    return f'<div data-download--modal-url-value="https://assets.mixkit.co/videos/{i}/{i}-1080.mp4" data-download--modal-item-id-value="{i}" data-download--modal-item-resolution-value="1080p">'.encode()


class AcquisitionTests(unittest.TestCase):
    def test_cross_topic_shot_bound_and_digest(self):
        cases = [reviewed(1, "semiconductor fabrication", "A silicon wafer is patterned."),
                 reviewed(2, "Roman aqueduct", "Water flowed downhill through channels."),
                 reviewed(3, "railway station", "Travelers board a train."),
                 reviewed(4, "currency exchange", "Exchange rates fluctuate.")]
        urls = []
        def fetch(url, mime, limit, deadline, output=None):
            urls.append(url)
            i = str((len(urls)-1)//3+1)
            if output is not None:
                data = ("synthetic fixture "+i).encode()
                output.write(data)
                return len(data), hashlib.sha256(data).hexdigest()
            return page(i) if len(urls)%3 == 1 else modal(i)
        with tempfile.TemporaryDirectory() as tmp, patch.object(m, "fetch", side_effect=fetch):
            manifest = m.acquire(cases, Path(tmp)/"result")
            entries = h.load_handoff(manifest)
            self.assertEqual(len(entries), 4)
            for item in cases:
                entry, = h.candidates(entries, item["query"], item["narration"])
                self.assertFalse(h.candidates(entries, item["query"], "Unrelated narration"))
                h.copy_verified(entry, Path(tmp)/"copied.mp4")
                self.assertEqual(hashlib.sha256((Path(tmp)/"copied.mp4").read_bytes()).hexdigest(), entry["asset_sha256"])
            self.assertEqual(len(urls), 12)

    def test_reference_only_unknown_rights_and_unsafe_sources_never_fetch(self):
        base = reviewed(1, "computer", "A computer works.")
        for change in ({"status":"reference_only"}, {"restrictions_cleared":False},
                       {"license":"unknown"}, {"source":"https://mixkit.co.evil.test/free-stock-video/x-1/"},
                       {"source":"https://mixkit.co/free-stock-video/x-1/?next=bad"},
                       {"source":"https://mixkit.co/free-stock-video/x-1/\n"}):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as tmp, patch.object(m,"fetch") as fetch:
                with self.assertRaises(ValueError):
                    m.acquire([{**base, **change}], Path(tmp)/"result")
                fetch.assert_not_called()

    def test_changed_page_modal_or_bytes_cleanup(self):
        bad_pages = [page(1).replace(b"videoFree",b"videoRestricted"),
                     page(1)+b'<a data-license="videoRestricted">Restricted</a>',
                     page(1).replace(b"1080p",b"720p"),
                     page(1)+page(1)]
        for responses in [(p,) for p in bad_pages] + [(page(1), v) for v in (
                modal(2),modal(1).replace(b"assets.mixkit.co",b"evil.test"),
                modal(1).replace(b".mp4",b".mp4?x=1"),modal(1)+modal(1))]:
            with self.subTest(responses=responses), tempfile.TemporaryDirectory() as tmp, patch.object(m,"fetch",side_effect=responses) as f:
                target = Path(tmp)/"result"
                with self.assertRaises(ValueError):
                    m.acquire([reviewed(1,"railway","Train leaves.")],target)
                self.assertEqual(f.call_count,len(responses))
                self.assertFalse(target.exists())
        with tempfile.TemporaryDirectory() as tmp, patch.object(m,"fetch",side_effect=[page(1),modal(1),(1,"a"*64)]):
            with self.assertRaises(ValueError):
                m.acquire([{**reviewed(1,"railway","Train leaves."),"sha256":"b"*64}],Path(tmp)/"result")
            self.assertFalse((Path(tmp)/"result").exists())

    def test_existing_directory_and_duplicate_ids_untouched(self):
        item = reviewed(1,"railway","Train leaves.")
        with tempfile.TemporaryDirectory() as tmp, patch.object(m,"fetch") as fetch:
            with self.assertRaises(FileExistsError):
                m.acquire([item],Path(tmp))
            with self.assertRaises(ValueError):
                m.acquire([item,item],Path(tmp)/"new")
            fetch.assert_not_called()

    def test_bounded_http_response(self):
        class Response(io.BytesIO):
            status = 200
            def __init__(self, data, headers):
                super().__init__(data)
                self.headers = Message()
                for k,v in headers:
                    self.headers[k]=v
        for body, headers in [(b"12345",[("Content-Type","video/mp4")]),
                              (b"1",[("Content-Type","video/mp4"),("Content-Length","2")]),
                              (b"1",[("Content-Type","text/html")]),
                              (b"1",[("Content-Type","video/mp4"),("Content-Encoding","gzip")]),
                              (b"1",[("Content-Type","video/mp4"),("Content-Length","1"),("Content-Length","1")])]:
            with self.subTest(headers=headers), patch.object(m,"build_opener") as opener:
                opener.return_value.open.return_value = Response(body,headers)
                with self.assertRaises(ValueError):
                    m.fetch("https://assets.mixkit.co/example","video/mp4",4,time.monotonic()+10,io.BytesIO())
        self.assertIsNone(m.NoRedirect().redirect_request(None,None,302,None,None,"https://evil.test"))


if __name__ == "__main__":
    unittest.main()
