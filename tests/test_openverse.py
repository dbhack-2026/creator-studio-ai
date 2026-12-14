from unittest.mock import patch, Mock
from creator_studio.openverse import discover_images

def test_discovery_filters_and_preserves_attribution():
    good = dict(license="by",license_version="4.0",url="https://example.org/image.jpg",
        foreign_landing_url="https://example.org/source",license_url="https://creativecommons.org/licenses/by/4.0/",
        creator="Artist")
    response = Mock(status_code=200)
    response.json.return_value = {"results":[good,dict(good,license="by-nc"),dict(good,creator=None),
        dict(good,url="http://example.org/image.jpg")]}
    with patch("creator_studio.openverse.requests.get",return_value=response) as get:
        result = discover_images("smart glasses")
        assert len(result)==1
        assert result[0]["photographer"]=="Artist"
        assert result[0]["verification"]=="unverified"
        assert get.call_args.kwargs["allow_redirects"] is False
