from unittest.mock import Mock
import pytest
from creator_studio import archive_media

@pytest.mark.parametrize("query",["smart glasses","volcanic eruption","mountain railway"])
def test_discovery(query,monkeypatch):
    search=Mock(status_code=200)
    search.json.return_value={"response":{"docs":[{"identifier":"example"}]}}
    metadata=Mock(status_code=200)
    data={"metadata":{"title":query,"creator":"Author","licenseurl":"https://creativecommons.org/licenses/by/4.0/"},"files":[{"name":"clip.mp4","size":"10000"}]}
    metadata.json.return_value=data
    monkeypatch.setattr(archive_media.requests,"get",Mock(side_effect=[search,metadata]))
    assert archive_media.discover(query)[0]["provider"]=="archive"
    data["metadata"]["licenseurl"]="https://example.org/unknown"
    monkeypatch.setattr(archive_media.requests,"get",Mock(side_effect=[search,metadata]))
    assert archive_media.discover(query)==[]

def test_host():
    assert archive_media.allowed("https://archive.org/download/example/clip.mp4")
    assert not archive_media.allowed("https://archive.org.evil.test/download/example/clip.mp4")
