"""Offline editorial planning. Templates are drafts, not factual research."""
import re
from urllib.parse import urlsplit
from .engine import validate
from .visual_plan import discovery_queries

def plan_story(topic: str, facts: list[str] | None = None, source_urls: list[str] | None = None) -> dict:
    topic = " ".join(topic.split())
    if not 1 <= len(topic) <= 80:
        raise ValueError("Topic must contain 1–80 characters")
    facts = facts or []
    if len(facts)>2 or any(not 1<=len(x.split())<=16 or len(x)>180 for x in facts):
        raise ValueError("Supply up to two reviewed facts of 16 words each")
    source_urls = source_urls or []
    if source_urls and len(source_urls) != len(facts):
        raise ValueError("Supply one source URL per fact, or omit all URLs")
    for url in source_urls:
        if len(url) > 2048 or any(c.isspace() or ord(c) < 32 for c in url):
            raise ValueError("Invalid source URL")
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username is not None or parsed.password is not None:
            raise ValueError("Source URLs must be HTTP(S) without credentials")
    provenance = [{"scene_index": i + 1, "claim": fact, "source_url": source_urls[i] if source_urls else None,
                   "verification": "unverified"} for i, fact in enumerate(facts)]
    hook = "What should you know about " + topic.rstrip("?.!") + "?"
    # Keep the topic in the headline when a phrase is too long for narration.
    if len(hook.split())>18:
        hook = "What makes this subject worth exploring?"
    items = [
        {"heading":topic,"narration":hook,"visual":"orbit"},
        {"heading":"What we know","narration":facts[0] if facts else "First, separate what already exists from what is still a possibility.","visual":"chip"},
        {"heading":"Context","narration":facts[1] if len(facts)>1 else "Look at the evidence and consider what remains uncertain.","visual":"network"},
        {"heading":"Takeaway","narration":"What would you like to understand next?","visual":"horizon"},
    ]
    # Long user facts and a long topic must never bypass compact limits.
    if sum(len(s["narration"].split()) for s in items)>70:
        items[0]["narration"]="What makes this subject worth exploring?"
    # Keep stock opt-in unchanged; queries are useful when the operator enables it.
    subject = " ".join(re.findall(r"[a-zA-Z0-9]+", topic)[:8])
    # Each reviewed fact is attached to its actual narration scene. Shot cues
    # remain topic-independent; supplied evidence can narrow the search.
    shot_terms = ("", "detail", "context", "overview")
    for index, (item, shot) in enumerate(zip(items, shot_terms)):
        query = (subject + " " + shot).strip()
        if 1 <= index <= len(facts):
            alternatives = discovery_queries(subject, item["narration"])
            if len(alternatives) > 1:
                query = alternatives[-1]
            if source_urls:
                item["source_url"] = source_urls[index - 1]
        item["query"] = query[:120]
    spec=validate({"title":topic,"scenes":items})
    return {"project":spec,"metadata":{"title":topic,
        "description":"A short exploration of "+topic+". Review all factual claims before publishing.",
        "keywords":list(dict.fromkeys(re.findall(r"[a-zA-Z0-9]+",topic.lower())))[:8],
        "provenance":provenance,"review_required":True,"research_verified":False,
        "method":"offline template; supplied facts are not independently verified"}}
