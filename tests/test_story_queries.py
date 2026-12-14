from creator_studio.planner import plan_story

def test_story_has_distinct_subject_queries():
    project = plan_story("Smart glasses")["project"]
    queries = [scene["query"] for scene in project["scenes"]]
    assert len(set(queries)) == 4
    assert all("Smart glasses" in query for query in queries)
    assert not project["stock"]
