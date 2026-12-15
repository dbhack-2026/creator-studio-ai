from unittest.mock import Mock
import pytest
from creator_studio import pexels

@pytest.mark.parametrize("query",["smart glasses","volcanic eruption","mountain railway"])
def test_discover(query,monkeypatch):
    monkeypatch.setenv("PEXELS_API_KEY","test")
    monkeypatch.setattr(pexels,"stock_admit",lambda root:None)
    response=Mock(status_code=200)
    response.json.return_value={"photos":[{"src":{"large2x":"https://images.pexels.com/photos/1/image.jpg"},"url":"https://www.pexels.com/photo/example-1/","photographer":"Example","alt":query}]}
    get=Mock(return_value=response)
    monkeypatch.setattr(pexels.requests,"get",get)
    assert pexels.discover(query)[0]["title"]==query
    assert get.call_args.kwargs["allow_redirects"] is False

def test_no_key(monkeypatch):
    monkeypatch.delenv("PEXELS_API_KEY",raising=False)
    assert pexels.discover("mountains")==[]

@pytest.mark.parametrize("url",["http://images.pexels.com/a","https://images.pexels.com.evil.test/a","https://user@images.pexels.com/a"])
def test_reject_host(url):
    assert not pexels.allowed(url)
