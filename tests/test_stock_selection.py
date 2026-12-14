from creator_studio.engine import select_stock

def test_stock_selection_prefers_unused_full_length():
    clips = [{"url":"a","source":"one","duration":20},
             {"url":"b","source":"two","duration":2},
             {"url":"c","source":"three","duration":8},
             {"url":"d","source":"three","duration":8}]
    assert [x["url"] for x in select_stock(clips, {"one"}, 6)] == ["c","b"]

def test_stock_selection_no_repeats_or_missing_duration_crash():
    clips = [{"url":"a","duration":None},{"url":"b","duration":5}]
    assert [x["url"] for x in select_stock(clips, {"b"}, 3)] == ["a"]
    assert select_stock(clips, {"a","b"}, 3) == []
