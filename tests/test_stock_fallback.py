from creator_studio.engine import iter_stock_candidates

def test_fallback_after_used_and_failed_provider():
    def unavailable():
        raise OSError("offline")
    providers = [lambda: [{"url": "used"}], unavailable,
                 lambda: [{"url": "fresh", "duration": 8}]]
    assert list(iter_stock_candidates(providers, {"used"}, 5)) == [{"url": "fresh", "duration": 8}]

def test_lazy_fallback_and_deduplication():
    calls = []
    def fallback():
        calls.append(True)
        return [{"url": "first"}, {"url": "second"}]
    candidates = iter_stock_candidates([lambda: [{"url": "first"}], fallback], set(), 5)
    assert next(candidates)["url"] == "first"
    assert calls == []
    assert [item["url"] for item in candidates] == ["second"]
    assert calls == [True]
