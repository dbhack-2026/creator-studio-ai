from creator_studio.documentary import beats

def test_documentary_beats():
    rows=beats()
    assert 10 <= len(rows) <= 18
    assert len({q for _,_,q in rows}) == len(rows)
    assert all(4 <= len(n.split()) <= 20 for _,n,_ in rows)
    assert 85 <= sum(len(n.split()) for _,n,_ in rows) <= 125
