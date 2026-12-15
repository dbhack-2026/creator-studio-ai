from unittest.mock import Mock
import pytest
from creator_studio import commons

@pytest.mark.parametrize("query",["smart glasses","volcanic eruption","mountain railway"])
def test_video_discovery(query,monkeypatch):
    info=dict(url="https://upload.wikimedia.org/wikipedia/commons/a/ab/clip.webm",descriptionurl="https://commons.wikimedia.org/wiki/File:clip.webm",mime="video/webm",width=1920,height=1080,size=1000000,extmetadata={"Artist":{"value":"Author"},"LicenseUrl":{"value":"https://creativecommons.org/licenses/by/4.0/"}})
    response=Mock(status_code=200)
    response.json.return_value={"query":{"pages":{"1":{"title":query+".webm","imageinfo":[info]}}}}
    get=Mock(return_value=response)
    monkeypatch.setattr(commons.requests,"get",get)
    assert commons.discover_video(query)[0]["kind"]=="video"
    assert "filetype:video" in get.call_args.kwargs["params"]["gsrsearch"]
    info["size"]=100*1024*1024
    assert commons.discover_video(query)==[]
    info["size"]=1000000
    info["extmetadata"]["Restrictions"]={"value":"restricted"}
    assert commons.discover_video(query)==[]
