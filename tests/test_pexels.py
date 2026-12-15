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

@pytest.mark.parametrize("query",["smart glasses","volcanic eruption","mountain railway"])
def test_video_provenance(query,monkeypatch):
    from creator_studio import engine
    monkeypatch.setenv("PEXELS_API_KEY","test")
    monkeypatch.setattr(engine,"stock_admit",lambda root:None)
    item={"url":"https://www.pexels.com/video/example-1/","user":{"name":"Example"},"duration":12,"video_files":[{"file_type":"video/mp4","width":1080,"height":1920,"link":"https://videos.pexels.com/video-files/1/a.mp4"}]}
    response=Mock()
    response.json.return_value={"videos":[item,{**item,"user":{}},{**item,"url":"https://example.org/video/1"}]}
    monkeypatch.setattr(engine.requests,"get",Mock(return_value=response))
    result=engine.search_stock(query)
    assert len(result)==1
    assert result[0]["provider"]=="pexels"
    assert result[0]["license_url"]=="https://www.pexels.com/license/"
