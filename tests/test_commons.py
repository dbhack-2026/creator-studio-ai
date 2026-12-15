from creator_studio.commons import allowed, discover
from unittest.mock import patch, Mock

def test_host_allowlist():
    assert allowed("https://upload.wikimedia.org/wikipedia/commons/a/a.jpg")
    for url in ["http://upload.wikimedia.org/wikipedia/commons/a.jpg","https://upload.wikimedia.org.evil.test/wikipedia/commons/a.jpg","https://upload.wikimedia.org@evil.test/wikipedia/commons/a.jpg"]:
        assert not allowed(url)

def test_license_filter():
    info = {"width":1920,"height":1080,"mime":"image/jpeg","url":"https://upload.wikimedia.org/wikipedia/commons/a.jpg",
            "descriptionurl":"https://commons.wikimedia.org/wiki/File:A.jpg",
            "extmetadata":{"Artist":{"value":"Artist"},"LicenseUrl":{"value":"https://creativecommons.org/licenses/by/4.0/"}}}
    r = Mock(status_code=200)
    r.json.return_value = {"query":{"pages":{"1":{"title":"File:Glasses.jpg","imageinfo":[info]}}}}
    with patch("creator_studio.commons.requests.get",return_value=r):
        assert discover("glasses")[0]["license"] == "CC-BY-4.0"
        info["extmetadata"]["Restrictions"] = {"value":"personality rights"}
        assert discover("glasses") == []


def test_reject_low_resolution():
    info = {"width":320,"height":240,"mime":"image/jpeg",
            "url":"https://upload.wikimedia.org/wikipedia/commons/a.jpg",
            "descriptionurl":"https://commons.wikimedia.org/wiki/File:A.jpg",
            "extmetadata":{"Artist":{"value":"Artist"},"LicenseUrl":{"value":"https://creativecommons.org/licenses/by/4.0/"}}}
    r = Mock(status_code=200)
    r.json.return_value = {"query":{"pages":{"1":{"title":"File:Glasses.jpg","imageinfo":[info]}}}}
    with patch("creator_studio.commons.requests.get",return_value=r):
        assert discover("glasses") == []


def test_canonical_license_without_trailing_slash():
    info = {"width":1920,"height":1080,"mime":"image/jpeg",
            "url":"https://upload.wikimedia.org/wikipedia/commons/a.jpg",
            "descriptionurl":"https://commons.wikimedia.org/wiki/File:A.jpg",
            "extmetadata":{"Artist":{"value":"Artist"},"LicenseUrl":{"value":"https://creativecommons.org/licenses/by/4.0"}}}
    r = Mock(status_code=200)
    r.json.return_value = {"query":{"pages":{"1":{"title":"File:Glasses.jpg","imageinfo":[info]}}}}
    with patch("creator_studio.commons.requests.get",return_value=r):
        assert discover("glasses")[0]["license"] == "CC-BY-4.0"
        info["extmetadata"]["LicenseUrl"]["value"] = "https://creativecommons.org/licenses/by-nc/4.0/"
        assert discover("glasses") == []


def test_compatible_attribution_versions():
    from creator_studio.commons import LICENSES
    for version in ("1.0", "2.0", "2.5", "3.0", "4.0"):
        assert LICENSES[f"https://creativecommons.org/licenses/by/{version}/"] == f"CC-BY-{version}"
    for variant in ("by-nc", "by-nd", "by-sa"):
        assert f"https://creativecommons.org/licenses/{variant}/4.0/" not in LICENSES


def test_reject_unrelated_titles_and_partial_subjects():
    info = {"width":1920,"height":1080,"mime":"image/jpeg",
            "url":"https://upload.wikimedia.org/wikipedia/commons/a.jpg",
            "descriptionurl":"https://commons.wikimedia.org/wiki/File:A.jpg",
            "extmetadata":{"Artist":{"value":"Artist"},"LicenseUrl":{"value":"https://creativecommons.org/licenses/by/4.0/"}}}
    r = Mock(status_code=200)
    with patch("creator_studio.commons.requests.get",return_value=r):
        for query, bad, good in [
            ("smart glasses", "Smart city bus", "Smart glasses"),
            ("solar eclipse", "Solar panel", "Solar eclipse"),
            ("Kyoto temple", "Kyoto railway", "Kyoto temple"),
        ]:
            r.json.return_value = {"query":{"pages":{"1":{"title":bad,"imageinfo":[info]}}}}
            assert discover(query) == []
            r.json.return_value = {"query":{"pages":{"1":{"title":good,"imageinfo":[info]}}}}
            assert len(discover(query)) == 1
            assert discover(query)[0]["title"] == good

def test_fallback_preserves_full_subject():
    from creator_studio.commons import discover_broad
    with patch("creator_studio.commons.discover_once",return_value=[]) as search:
        assert list(discover_broad("modern augmented reality glasses")) == []
        search.assert_called_once_with("modern augmented reality glasses")
