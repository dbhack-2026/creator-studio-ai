from creator_studio import openverse

def test_openverse_filters(monkeypatch):
    good=dict(url="https://live.staticflickr.com/1/photo.jpg",foreign_landing_url="https://www.flickr.com/photos/a/1",creator="Author",license="by",license_url="https://creativecommons.org/licenses/by/4.0/",width=1920,height=1080,title="Smart glasses")
    class Response:
        status_code=200
        def json(self):
            return {"results":[good,dict(good,license="by-nc"),dict(good,url="https://localhost/photo.jpg"),dict(good,width=100),dict(good,title="Unrelated"),dict(good,creator="")]}
    def search(*a, **kw):
        assert kw["params"]["source"] == "flickr,wikimedia"
        assert kw["allow_redirects"] is False
        return Response()
    monkeypatch.setattr(openverse.requests,"get",search)
    assert len(openverse.discover("smart glasses"))==1
    assert not openverse.allowed("https://live.staticflickr.com.evil.example/a")


def test_partial_subject_matches_rejected_across_topics(monkeypatch):
    base = dict(url="https://live.staticflickr.com/1/photo.jpg",
                foreign_landing_url="https://www.flickr.com/photos/a/1",
                creator="Author", license="by",
                license_url="https://creativecommons.org/licenses/by/4.0/",
                width=1920, height=1080)
    for query, wrong in [("smart glasses", "smart city bus"),
                         ("solar eclipse", "solar panel"),
                         ("Kyoto temple", "Kyoto railway")]:
        class Response:
            status_code = 200
            def json(self):
                return {"results": [dict(base, title=wrong),
                                    dict(base, title=query)]}
        monkeypatch.setattr(openverse.requests, "get", lambda *a, **kw: Response())
        results = openverse.discover(query)
        assert len(results) == 1
        assert results[0]["relevance"] == 1.0
        assert results[0]["title"] == query
